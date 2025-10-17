import os
import platform
import time
import subprocess
import threading
import queue
from collections import deque

import cv2
from loguru import logger


def _ensure_rtsp_over_tcp():
    key = "OPENCV_FFMPEG_CAPTURE_OPTIONS"
    base_opts = [
        "rtsp_transport;tcp",
        "rtsp_flags;prefer_tcp",
        "max_delay;500000",  # 500ms
        "probesize;32",
        "analyzeduration;0",
        "fflags;nobuffer",
        "fflags;discardcorrupt",
        "flags;low_delay",
        "err_detect;ignore_err",
    ]
    wanted = "|".join(base_opts)
    cur = os.environ.get(key)
    if not cur:
        os.environ[key] = wanted
        return
    have = {kv.split(";")[0] for kv in cur.split("|") if kv}
    extra = [kv for kv in base_opts if kv.split(";")[0] not in have]
    if extra:
        os.environ[key] = cur.rstrip("|") + "|" + "|".join(extra)


def _maybe_enable_hw_accel(cap: cv2.VideoCapture, device_index: int) -> bool:
    if not hasattr(cv2, "CAP_PROP_HW_ACCELERATION"):
        return False
    accel_modes = []
    for attr in ("VIDEO_ACCELERATION_D3D11", "VIDEO_ACCELERATION_ANY"):
        value = getattr(cv2, attr, None)
        if value is not None:
            accel_modes.append((attr, value))
    for name, value in accel_modes:
        try:
            if not cap.set(cv2.CAP_PROP_HW_ACCELERATION, value):
                continue
            current = int(cap.get(cv2.CAP_PROP_HW_ACCELERATION))
            if current != int(value):
                continue
            if hasattr(cv2, "CAP_PROP_HW_DEVICE"):
                cap.set(cv2.CAP_PROP_HW_DEVICE, device_index)
            logger.info(
                "Hardware video decode via {} enabled",
                name.replace("VIDEO_ACCELERATION_", ""),
            )
            return True
        except cv2.error as err:
            logger.warning(
                "Hardware acceleration {} rejected by backend: {}", name, err
            )
    return False


def _open_capture(source: str, prefer_hw: bool, hw_device_index: int):
    """OpenCV yolu."""
    if source.startswith("webcam:") or source.isdigit():
        index = int(source.split(":")[1]) if ":" in source else int(source)
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_V4L2
        cap = cv2.VideoCapture(index, backend)
        return cap, False
    if os.path.isfile(source):
        cap = cv2.VideoCapture(source)
        return cap, False
    if source.startswith("rtsp://"):
        _ensure_rtsp_over_tcp()
        cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG)
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
    else:
        cap = cv2.VideoCapture(source)

    using_hw = False
    if cap and cap.isOpened() and prefer_hw:
        using_hw = _maybe_enable_hw_accel(cap, hw_device_index)
        if not using_hw:
            logger.debug("Falling back to CPU decode for {}", source)
    return cap, using_hw


class StreamReader:
    def __init__(
        self,
        source: str,
        reconnect_delay: float = 1.0,
        loop_file: bool = True,
        prefer_hw_accel: bool = True,
        hw_device_index: int = 0,
        width: int = 1920,
        height: int = 1080,
        backend: str = "opencv",  # "opencv" | "ffmpeg"
        ffmpeg_hw: str = "cuda",  # "cuda" | None
        ffmpeg_loglevel: str = "warning",
        queue_size: int = 2,
        ffmpeg_bin: str | None = None,  # "C:/ffmpeg/bin/ffmpeg.exe" ya da None => PATH
        rtp_output_host: str = "127.0.0.1",  # RTP output host
        rtp_output_port: int | None = None,  # RTP output port
    ):
        self.source = source
        self.reconnect_delay = reconnect_delay
        self.loop_file = loop_file
        self.prefer_hw_accel = prefer_hw_accel
        self.hw_device_index = hw_device_index
        self._is_file = os.path.isfile(source)

        # OpenCV
        self.cap = None
        self._using_hw_accel = False

        # FFmpeg
        self.backend = backend
        self.width = width
        self.height = height
        self.ffmpeg_hw = ffmpeg_hw
        self.ffmpeg_loglevel = ffmpeg_loglevel
        self.ffmpeg_bin = ffmpeg_bin or os.environ.get("FFMPEG_BIN", "ffmpeg")
        self.proc = None
        self._q = queue.Queue(maxsize=queue_size)
        self._t = None
        self._stop = threading.Event()
        self._frame_bytes = self.width * self.height * 3  # bgr24
        self._stderr_tail = deque(maxlen=80)
        self._use_scale_cuda = False  # run-time keşif
        
        # RTP output
        self.rtp_output_host = rtp_output_host
        self.rtp_output_port = rtp_output_port
        self._rtp_proc = None
        self._rtp_enabled = rtp_output_port is not None
        self._rtp_active = False  # Track if RTP is actively streaming
        self._rtp_last_frame_time = 0.0
        self._rtp_stream_duration = 30.0  # Stream for 30 seconds after detection

    # ---------- yardımcılar ----------
    def _has_filter(self, name: str) -> bool:
        try:
            out = subprocess.check_output(
                [self.ffmpeg_bin, "-hide_banner", "-filters"],
                stderr=subprocess.STDOUT,
                text=True,
            )
            return name in out
        except Exception:
            return False

    def _drain_stderr(self, proc: subprocess.Popen):
        for line in iter(proc.stderr.readline, b""):
            try:
                s = line.decode(errors="ignore").rstrip()
            except Exception:
                s = str(line)
            if s:
                self._stderr_tail.append(s)

    # ---------- FFmpeg backend ----------

    def _ffmpeg_cmd(self):
        # GPU ölçek filtresi seçimi (RTX 3060)
        use_scale_npp = self._has_filter("scale_npp")
        use_scale_cuda = (self.ffmpeg_hw == "cuda") and self._has_filter("scale_cuda")

        if self.ffmpeg_hw == "cuda" and use_scale_npp:
            # NVDEC -> GPU scale (NPP) -> CPU'ya indir -> BGR24
            vf = f"scale_npp={self.width}:{self.height}:interp_algo=lanczos,hwdownload,format=nv12,format=bgr24"
        elif self.ffmpeg_hw == "cuda" and use_scale_cuda:
            # NVDEC -> GPU scale (scale_cuda) -> CPU'ya indir -> BGR24
            vf = f"scale_cuda={self.width}:{self.height},hwdownload,format=nv12,format=bgr24"
        elif self.ffmpeg_hw == "cuda":
            # NVDEC -> CPU'ya indir -> CPU scale -> BGR24
            vf = f"hwdownload,format=nv12,scale={self.width}:{self.height},format=bgr24"
        else:
            # Tamamı CPU
            vf = f"scale={self.width}:{self.height},format=bgr24"

        # Kaynak türünü belirle (RTSP mi SDP/RTP mi?)
        src = self.source
        is_rtsp = isinstance(src, str) and src.startswith("rtsp://")
        is_sdp_scheme = isinstance(src, str) and src.startswith("sdp://")
        is_sdp_file = isinstance(src, str) and src.lower().endswith(".sdp")

        # SDP şemasında gerçek dosya yolunu çıkar
        sdp_path = src[6:] if is_sdp_scheme else src

        common = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            self.ffmpeg_loglevel,
            # Donanım decode (GİRİŞTEN ÖNCE)
            "-hwaccel",
            "cuda",
            "-hwaccel_output_format",
            "cuda",
            "-c:v",
            "h264_cuvid",  # NVDEC (H.264)
            # Tolerans ayarları (girdi tarafı)
            "-fflags",
            "nobuffer",
            "-fflags",
            "discardcorrupt",
            "-err_detect",
            "ignore_err",
            "-flags",
            "low_delay",
            "-probesize",
            "1M",
            "-analyzeduration",
            "200000",
        ]

        args = list(common)

        if is_rtsp:
            # RTSP giriş opsiyonları yalnızca RTSP için
            args += [
                "-rtsp_transport",
                "tcp",
                "-rtsp_flags",
                "prefer_tcp",
                "-i",
                src,
            ]
        elif is_sdp_scheme or is_sdp_file:
            # SDP/RTP için protokol whitelisti gerekli (RTP/RTCP ve dosya okuma)
            args += [
                "-protocol_whitelist",
                "file,udp,rtp,tcp",
                "-i",
                sdp_path,
            ]
        else:
            # Diğer kaynaklar (dosya vb.)
            # -re flag'i ile native frame rate'de oku (video dosyaları için)
            args += ["-re", "-i", src]

        # Çıkış (ham BGR24)
        args += [
            "-an",
            "-vf",
            vf,
            "-pix_fmt",
            "bgr24",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        return args

    def _ffmpeg_reader(self):
        while not self._stop.is_set():
            # filtre keşfi (bir kere veya her döngüde)
            if self.ffmpeg_hw == "cuda" and not self._use_scale_cuda:
                self._use_scale_cuda = self._has_filter("scale_cuda")

            try:
                self.proc = subprocess.Popen(
                    self._ffmpeg_cmd(),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=10**7,
                )
            except FileNotFoundError:
                logger.error(
                    "ffmpeg bulunamadı. PATH'e C:\\ffmpeg\\bin ekleyin veya ffmpeg_bin parametresi verin."
                )
                return

            # stderr tail topla
            err_thr = threading.Thread(
                target=self._drain_stderr, args=(self.proc,), daemon=True
            )
            err_thr.start()

            stdout = self.proc.stdout
            acc = b""
            while not self._stop.is_set():
                # proses öldüyse hatayı logla ve reconnect
                if self.proc.poll() is not None:
                    rc = self.proc.returncode
                    tail = "\n".join(self._stderr_tail)
                    logger.error("FFmpeg exited (code {}). Tail:\n{}", rc, tail)
                    break

                need = self._frame_bytes - len(acc)
                chunk = stdout.read(need)
                if not chunk:
                    # boş geldi; kısa bekle ve loop başına dön
                    time.sleep(0.02)
                    continue

                acc += chunk
                if len(acc) == self._frame_bytes:
                    import numpy as np

                    frame = np.frombuffer(acc, dtype=np.uint8).reshape(
                        self.height, self.width, 3
                    ).copy()
                    acc = b""
                    if self._q.full():
                        try:
                            self._q.get_nowait()
                        except queue.Empty:
                            pass
                    self._q.put(frame)

            # temizle ve reconnect
            try:
                self.proc.kill()
            except Exception:
                pass
            
            # Video dosyası için normal exit (code 0) ise ve loop_file=False ise dur
            if self._is_file and not self.loop_file and rc == 0:
                logger.info("Video file finished, stopping stream reader")
                break
            
            time.sleep(self.reconnect_delay)

    def _start_ffmpeg(self):
        if self._t and self._t.is_alive():
            return True
        self._stop.clear()
        self._t = threading.Thread(target=self._ffmpeg_reader, daemon=True)
        self._t.start()
        return True

    # ---------- OpenCV backend ----------
    def _open_opencv(self) -> bool:
        self.cap, self._using_hw_accel = _open_capture(
            self.source, self.prefer_hw_accel, self.hw_device_index
        )
        if not self.cap or not self.cap.isOpened():
            logger.error("Failed to open video source: {}", self.source)
            return False
        if self._using_hw_accel:
            logger.info(
                "RTSP GPU decode active on device {} for {}",
                self.hw_device_index,
                self.source,
            )
        return True

    # ---------- unified API ----------
    def _open(self) -> bool:
        if self.backend == "ffmpeg":
            return self._start_ffmpeg()
        return self._open_opencv()

    def frames(self):
        if not self._open():
            yield None
            return

        if self.backend == "ffmpeg":
            while True:
                try:
                    frame = self._q.get(timeout=2)
                    yield frame
                except queue.Empty:
                    # proses öldüyse beklemek yerine uyarı ver
                    if self.proc and self.proc.poll() is not None:
                        logger.warning(
                            "FFmpeg process not running; waiting for reconnect..."
                        )
                    else:
                        logger.warning(
                            "FFmpeg queue timeout; reconnect cycle may be in progress"
                        )
                    continue

        # OpenCV yolu
        bad_reads = 0
        while self.backend == "opencv":
            ok, frame = self.cap.read()
            if not ok or frame is None:
                bad_reads += 1
                if self._is_file and self.loop_file:
                    logger.info("File reached EOF, looping back to the start.")
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    bad_reads = 0
                    continue
                if bad_reads <= 3:
                    time.sleep(0.05)
                    continue
                logger.warning(
                    "Frame read failed {}x. Reopening {}...", bad_reads, self.source
                )
                bad_reads = 0
                try:
                    self.cap.release()
                except Exception:
                    pass
                time.sleep(self.reconnect_delay)
                if not self._open_opencv():
                    time.sleep(self.reconnect_delay)
                try:
                    self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                except Exception:
                    pass
                continue

            bad_reads = 0
            if getattr(frame, "ndim", 0) == 3:
                yield frame

    def _start_rtp_sender(self):
        """Start FFmpeg process to send frames via RTP."""
        if not self._rtp_enabled:
            return
        
        # Close existing process if any
        if self._rtp_proc:
            self._stop_rtp_sender()
        
        try:
            rtp_url = f"rtp://{self.rtp_output_host}:{self.rtp_output_port}"
            cmd = [
                self.ffmpeg_bin,
                "-hide_banner",
                "-loglevel", "error",
                "-f", "rawvideo",
                "-pix_fmt", "bgr24",
                "-s", f"{self.width}x{self.height}",
                "-framerate", "25",  # Input framerate
                "-i", "pipe:0",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-tune", "zerolatency",
                "-g", "50",  # GOP size
                "-bf", "0",  # No B-frames for low latency
                "-r", "25",  # Output framerate
                "-f", "rtp",
                rtp_url
            ]
            
            self._rtp_proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=10**7
            )
            self._rtp_active = True
            self._rtp_last_frame_time = time.time()
            logger.info("RTP sender started (detection-triggered): {}", rtp_url)
        except Exception as e:
            logger.error("Failed to start RTP sender: {}", e)
            self._rtp_proc = None
            self._rtp_active = False
    
    def _stop_rtp_sender(self):
        """Stop the RTP sender process."""
        if self._rtp_proc:
            try:
                self._rtp_proc.stdin.close()
                self._rtp_proc.terminate()
                self._rtp_proc.wait(timeout=1)
                logger.info("RTP sender stopped")
            except Exception:
                try:
                    self._rtp_proc.kill()
                except Exception:
                    pass
            finally:
                self._rtp_proc = None
                self._rtp_active = False
    
    def trigger_rtp_stream(self):
        """Trigger RTP streaming for a duration after detection."""
        if not self._rtp_enabled:
            return
        
        # Start sender if not active
        if not self._rtp_active or not self._rtp_proc:
            self._start_rtp_sender()
        
        # Reset the timer
        self._rtp_last_frame_time = time.time()
    
    def _send_frame_to_rtp(self, frame):
        """Send a single frame to RTP output if streaming is active."""
        if not self._rtp_enabled or not self._rtp_active:
            return
        
        # Check if we should stop streaming (timeout)
        if time.time() - self._rtp_last_frame_time > self._rtp_stream_duration:
            logger.info("RTP stream timeout, stopping sender")
            self._stop_rtp_sender()
            return
        
        if not self._rtp_proc:
            return
        
        try:
            if self._rtp_proc.poll() is not None:
                logger.warning("RTP sender died, restarting...")
                self._start_rtp_sender()
                return
            
            # Convert frame to bytes and send
            frame_bytes = frame.tobytes()
            self._rtp_proc.stdin.write(frame_bytes)
            self._rtp_proc.stdin.flush()
        except BrokenPipeError:
            logger.warning("RTP pipe broken, restarting sender...")
            self._rtp_proc = None
            self._rtp_active = False
            self._start_rtp_sender()
        except Exception as e:
            logger.error("Error sending frame to RTP: {}", e)

    def close(self):
        if self.backend == "ffmpeg":
            self._stop.set()
            if self.proc:
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=1)
                except Exception:
                    pass
            # Thread is daemon, no need to join - it will die with main process
        else:
            try:
                if self.cap:
                    self.cap.release()
            except Exception:
                pass
        
        # Close RTP sender
        if self._rtp_proc:
            self._stop_rtp_sender()
