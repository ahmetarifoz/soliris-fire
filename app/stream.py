import os
import platform
import time
import subprocess
import threading
import queue
from collections import deque

import cv2
import requests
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
        rtp_output_host: str | None = None,  # RTP output host (None = auto-detect from source)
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
        
        # RTP output - auto-detect host/port from source if not specified
        self._parse_rtp_info_from_source()
        self.rtp_output_host = rtp_output_host or self._detected_host or "127.0.0.1"
        self.rtp_output_port = rtp_output_port
        self._rtp_proc = None
        self._rtp_enabled = rtp_output_port is not None
        self._rtp_active = False  # Track if RTP is actively streaming
        self._rtp_last_frame_time = 0.0
        self._rtp_stream_duration = 1600.0  # Stream for 30 seconds after detection
        self._rtp_reconnect_attempts = 0
        self._rtp_max_reconnect_attempts = 30
        self._rtp_reconnect_delay = 3.0  # Initial delay in seconds
        self._rtp_last_reconnect_time = 0.0
        # Health check: detect frozen streams
        self._rtp_last_successful_send = 0.0
        self._rtp_health_check_interval = 5.0  # Check every 10 seconds
        self._rtp_freeze_timeout = 10.0  # Restart if no frames sent for 30s
        
        # OP500 integration
        self.op500_base_url = None  # Will be set from config
        self.op500_enabled = False
        
        # Detector reference for detection state checking
        self._detector = None  # Will be set externally

    # ---------- yardımcılar ----------
    def _parse_rtp_info_from_source(self):
        """Parse RTP host/port/payload from SDP file or UDP source."""
        self._detected_host = None
        self._detected_port = None
        self._detected_payload_type = 96  # Default H.264 payload type
        self._detected_packetization_mode = 1  # Default
        
        # Check if source is SDP file
        if self.source.lower().endswith(".sdp") or "sdp://" in self.source.lower():
            sdp_path = self.source.replace("sdp://", "")
            try:
                with open(sdp_path, "r") as f:
                    for line in f:
                        # Parse connection line: c=IN IP4 10.40.240.79
                        if line.startswith("c=IN IP4"):
                            parts = line.strip().split()
                            if len(parts) >= 3:
                                self._detected_host = parts[2]
                        # Parse media line: m=video 10160 RTP/AVP 127
                        elif line.startswith("m=video"):
                            parts = line.strip().split()
                            if len(parts) >= 2:
                                try:
                                    self._detected_port = int(parts[1])
                                except ValueError:
                                    pass
                            # Get payload type (last number)
                            if len(parts) >= 4:
                                try:
                                    self._detected_payload_type = int(parts[3])
                                except ValueError:
                                    pass
                        # Parse packetization mode: a=fmtp:127 packetization-mode=1
                        elif line.startswith("a=fmtp:"):
                            if "packetization-mode=" in line:
                                import re
                                match = re.search(r"packetization-mode=(\d+)", line)
                                if match:
                                    self._detected_packetization_mode = int(match.group(1))
                if self._detected_host and self._detected_port:
                    logger.info("Auto-detected RTP target from SDP: {}:{} (payload={}, packetization={})", 
                              self._detected_host, self._detected_port, 
                              self._detected_payload_type, self._detected_packetization_mode)
            except Exception as e:
                logger.debug("Could not parse SDP file for RTP info: {}", e)
        
        # Check if source is UDP URL
        elif "udp://" in self.source.lower():
            import re
            match = re.search(r"udp://([^:]+):(\d+)", self.source)
            if match:
                self._detected_host = match.group(1)
                self._detected_port = int(match.group(2))
                logger.info("Auto-detected RTP target from UDP source: {}:{}", 
                          self._detected_host, self._detected_port)
    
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

        # Quality enhancement filters
        if self.ffmpeg_hw == "cuda" and use_scale_npp:
            # NVDEC -> GPU scale (NPP) -> Denoise -> Sharpen -> CPU'ya indir -> BGR24
            # Super sampling for best quality + post-processing
            vf = (
                f"scale_npp={self.width}:{self.height}:interp_algo=super,"
                f"hwdownload,format=nv12,"
                f"hqdn3d=1.5:1.5:6:6,"  # Denoise (light)
                f"unsharp=5:5:0.8:5:5:0.0,"  # Sharpen
                f"eq=contrast=1.05:brightness=0.02:saturation=1.1,"  # Color enhancement
                f"format=bgr24"
            )
        elif self.ffmpeg_hw == "cuda" and use_scale_cuda:
            # NVDEC -> GPU scale (scale_cuda) -> Post-processing -> CPU'ya indir -> BGR24
            vf = (
                f"scale_cuda={self.width}:{self.height}:interp_algo=lanczos,"
                f"hwdownload,format=nv12,"
                f"hqdn3d=1.5:1.5:6:6,"  # Denoise
                f"unsharp=5:5:0.8:5:5:0.0,"  # Sharpen
                f"eq=contrast=1.05:brightness=0.02:saturation=1.1,"  # Color enhancement
                f"format=bgr24"
            )
        elif self.ffmpeg_hw == "cuda":
            # NVDEC -> CPU'ya indir -> CPU scale + post-processing -> BGR24
            vf = (
                f"hwdownload,format=nv12,"
                f"scale={self.width}:{self.height}:flags=lanczos,"  # Best scaling
                f"hqdn3d=1.5:1.5:6:6,"  # Denoise
                f"unsharp=5:5:0.8:5:5:0.0,"  # Sharpen
                f"eq=contrast=1.05:brightness=0.02:saturation=1.1,"  # Color enhancement
                f"format=bgr24"
            )
        else:
            # Tamamı CPU - Full quality pipeline
            vf = (
                f"scale={self.width}:{self.height}:flags=lanczos,"
                f"hqdn3d=1.5:1.5:6:6,"  # Denoise
                f"unsharp=5:5:0.8:5:5:0.0,"  # Sharpen
                f"eq=contrast=1.05:brightness=0.02:saturation=1.1,"  # Color enhancement
                f"format=bgr24"
            )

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
            # Donanım decode optimizasyonları (GİRİŞTEN ÖNCE)
            "-hwaccel",
            "cuda",
            "-hwaccel_output_format",
            "cuda",
            "-hwaccel_device",
            "0",  # GPU 0
            "-extra_hw_frames",
            "10",  # Extra GPU buffer frames (increased for quality)
            "-c:v",
            "h264_cuvid",  # NVDEC (H.264)
            "-deint",
            "adaptive",  # Deinterlacing for better quality
            "-drop_second_field",
            "0",  # Keep both fields for quality
            "-surfaces",
            "10",  # Number of decode surfaces (increased)
            "-resize",
            f"{self.width}x{self.height}",  # Hardware resize in decoder
            # Quality flags
            "-flags2",
            "+export_mvs",  # Export motion vectors for better quality
            # Tolerans ayarları (girdi tarafı)
            "-fflags",
            "+nobuffer+fastseek+flush_packets",
            "-err_detect",
            "ignore_err",
            "-flags",
            "low_delay",
            "-strict",
            "experimental",
            "-probesize",
            "100M",  # Increased for RTP streams (was 50M)
            "-analyzeduration",
            "10000000",  # 10 seconds (was 5s)
            "-thread_queue_size",
            "512",  # Larger thread queue for better performance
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
    
    def _stop_ffmpeg(self):
        """Stop FFmpeg process without closing the StreamReader."""
        self._stop.set()
        if self.proc:
            try:
                self.proc.kill()
                self.proc.wait(timeout=1)
            except Exception:
                pass
            self.proc = None
        # Clear the queue
        while not self._q.empty():
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        logger.info("FFmpeg process stopped (detection disabled)")

    def frames(self):
        # Detection disabled iken stream başlatma
        if self._detector and not self._detector.detection_enabled:
            logger.info("Detection disabled, waiting for enable signal before starting stream...")
            while self._detector and not self._detector.detection_enabled:
                time.sleep(0.5)
            logger.info("Detection enabled, starting stream...")
        
        if not self._open():
            yield None
            return

        if self.backend == "ffmpeg":
            while True:
                # Detection disabled olursa stream'i durdur
                if self._detector and not self._detector.detection_enabled:
                    logger.info("Detection disabled, pausing stream...")
                    self._stop_ffmpeg()
                    while self._detector and not self._detector.detection_enabled:
                        time.sleep(0.5)
                    logger.info("Detection re-enabled, resuming stream...")
                    if not self._open():
                        yield None
                        return
                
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

    def _register_sender_with_op500(self):
        """Register RTP sender with OP500 before starting stream."""
        if not self.op500_enabled or not self.op500_base_url:
            logger.debug("OP500 not enabled, skipping sender registration")
            return True  # Skip if OP500 not enabled
        
        try:
            url = f"{self.op500_base_url.rstrip('/')}/detectors/sender/add"
            payload = {
                "host": self.rtp_output_host,
                "port": self.rtp_output_port,
                "codec": "h264",
                "payload_type": getattr(self, '_detected_payload_type', 96)
            }
            
            logger.info("📡 [SENDER/ADD] Registering RTP sender with OP500...")
            logger.info("   [SENDER/ADD] URL: {}", url)
            logger.info("   [SENDER/ADD] Payload: {}", payload)
            logger.info("   [SENDER/ADD] OP500 enabled: {}", self.op500_enabled)
            logger.info("   [SENDER/ADD] OP500 base URL: {}", self.op500_base_url)
            logger.info("   [SENDER/ADD] RTP output host: {}", self.rtp_output_host)
            logger.info("   [SENDER/ADD] RTP output port: {}", self.rtp_output_port)
            
            logger.info("   [SENDER/ADD] Sending POST request...")
            response = requests.post(url, json=payload, timeout=5)
            logger.info("   [SENDER/ADD] POST request completed")
            
            logger.info("   [SENDER/ADD] Response status: {}", response.status_code)
            logger.info("   [SENDER/ADD] Response headers: {}", dict(response.headers))
            logger.info("   [SENDER/ADD] Response body: {}", response.text[:500])
            
            if response.status_code == 200 or response.status_code == 201:
                logger.info("✅ [SENDER/ADD] OP500 sender registration successful")
                return True
            else:
                logger.warning("❌ [SENDER/ADD] OP500 sender registration failed (status={}): {}", 
                             response.status_code, response.text[:200])
                return False
                
        except requests.exceptions.Timeout as e:
            logger.error("❌ [SENDER/ADD] Request timeout: {}", e)
            import traceback
            logger.error("[SENDER/ADD] Traceback: {}", traceback.format_exc())
            return False
        except requests.exceptions.ConnectionError as e:
            logger.error("❌ [SENDER/ADD] Connection error: {}", e)
            import traceback
            logger.error("[SENDER/ADD] Traceback: {}", traceback.format_exc())
            return False
        except Exception as e:
            logger.error("❌ [SENDER/ADD] Failed to register sender with OP500: {}", e)
            import traceback
            logger.error("[SENDER/ADD] Traceback: {}", traceback.format_exc())
            return False
    
    def _start_rtp_sender(self):
        """Start FFmpeg process to send frames via RTP with SDP-compatible settings."""
        if not self._rtp_enabled:
            logger.debug("[RTP START] RTP not enabled, skipping")
            return
        
        # Register with OP500 first time (sender/add)
        # This tells OP500 "I will send to this port"
        if not hasattr(self, '_rtp_registered'):
            self._rtp_registered = False
            logger.debug("[RTP START] Initializing _rtp_registered flag to False")
        
        logger.info("[RTP START] RTP registration status: _rtp_registered={}", self._rtp_registered)
        logger.info("[RTP START] RTP active status: _rtp_active={}", self._rtp_active)
        logger.info("[RTP START] RTP proc exists: {}", self._rtp_proc is not None)
        
        # Check if already active and running
        if self._rtp_active and self._rtp_proc and self._rtp_proc.poll() is None:
            logger.info("[RTP START] RTP sender already active and running, skipping")
            return
        
        # Clean up any dead process
        if self._rtp_proc:
            logger.warning("[RTP START] Found existing RTP process (possibly dead), cleaning up...")
            try:
                self._rtp_proc.kill()
            except Exception:
                pass
            self._rtp_proc = None
            self._rtp_active = False
            logger.info("[RTP START] Cleaned up old process")
        
        if not self._rtp_registered:
            logger.info("[RTP START] Attempting OP500 sender registration...")
            if self._register_sender_with_op500():
                self._rtp_registered = True
                logger.info("[RTP START] ✅ Sender registration successful, flag set to True")
            else:
                logger.warning("[RTP START] ⚠️ OP500 sender registration (add) failed, continuing anyway")
        else:
            logger.info("[RTP START] Sender already registered, skipping registration")
        
        try:
            rtp_url = f"rtp://{self.rtp_output_host}:{self.rtp_output_port}"
            
            # Get SDP parameters
            payload_type = getattr(self, '_detected_payload_type', 96)
            packetization_mode = getattr(self, '_detected_packetization_mode', 1)
            
            # Try NVENC for GPU encoding, fallback to CPU if not available
            # Check if NVENC is available (driver version check)
            use_nvenc = False  # Disabled for now due to driver version mismatch
            # TODO: Enable when driver is updated to support NVENC API 13.0+
            
            if use_nvenc and self.ffmpeg_hw == "cuda":
                # GPU encoding with NVENC
                cmd = [
                    self.ffmpeg_bin,
                    "-hide_banner",
                    "-loglevel", "warning",
                    "-f", "rawvideo",
                    "-pix_fmt", "bgr24",
                    "-s", f"{self.width}x{self.height}",
                    "-framerate", "25",
                    "-thread_queue_size", "512",  # Larger input queue
                    "-i", "pipe:0",
                    "-c:v", "h264_nvenc",  # NVIDIA hardware encoder
                    "-preset", "p1",  # Fastest preset (p1-p7)
                    "-tune", "ll",  # Low latency
                    "-rc", "cbr",  # Constant bitrate
                    "-b:v", "4M",  # 4 Mbps
                    "-maxrate", "4M",
                    "-bufsize", "2M",
                    "-g", "50",  # GOP size
                    "-bf", "0",  # No B-frames
                    "-profile:v", "baseline",
                    "-level", "4.2",
                    "-spatial-aq", "1",  # Spatial AQ for better quality
                    "-temporal-aq", "1",  # Temporal AQ
                    "-rc-lookahead", "0",  # No lookahead for low latency
                    "-delay", "0",  # Zero delay
                    "-zerolatency", "1",  # Zero latency mode
                    "-pix_fmt", "yuv420p",
                    "-an",
                    "-f", "rtp",
                    "-payload_type", str(payload_type),
                    rtp_url
                ]
            else:
                # CPU encoding (optimized for speed)
                cmd = [
                    self.ffmpeg_bin,
                    "-hide_banner",
                    "-loglevel", "warning",
                    "-f", "rawvideo",
                    "-pix_fmt", "bgr24",
                    "-s", f"{self.width}x{self.height}",
                    "-framerate", "25",
                    "-thread_queue_size", "512",
                    "-i", "pipe:0",
                    "-c:v", "libx264",
                    "-preset", "ultrafast",
                    "-tune", "zerolatency",
                    "-threads", "4",  # Use 4 CPU threads
                    "-g", "50",
                    "-bf", "0",
                    "-profile:v", "baseline",
                    "-level", "4.2",
                    "-crf", "28",  # Constant rate factor (lower = better quality, 28 = good balance)
                    "-maxrate", "4M",
                    "-bufsize", "2M",
                    "-pix_fmt", "yuv420p",
                    "-an",
                    "-f", "rtp",
                    "-payload_type", str(payload_type),
                    rtp_url
                ]
            
            self._rtp_proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=10**7
            )
            
            # Start stderr reader thread
            def read_stderr():
                for line in iter(self._rtp_proc.stderr.readline, b''):
                    try:
                        msg = line.decode('utf-8', errors='ignore').strip()
                        if msg:
                            logger.warning("RTP FFmpeg: {}", msg)
                    except Exception:
                        pass
            
            import threading
            stderr_thread = threading.Thread(target=read_stderr, daemon=True)
            stderr_thread.start()
            
            self._rtp_active = True
            self._rtp_last_frame_time = time.time()
            self._rtp_last_successful_send = time.time()  # Reset health check
            self._rtp_reconnect_attempts = 0  # Reset reconnect counter on success
            encoder = "h264_nvenc (GPU)" if use_nvenc else "libx264 (CPU)"
            logger.info("RTP sender started (detection-triggered): {} [encoder={}, payload_type={}, packetization_mode={}]", 
                       rtp_url, encoder, payload_type, packetization_mode)
        except Exception as e:
            logger.error("Failed to start RTP sender: {}", e)
            self._rtp_proc = None
            self._rtp_active = False
    
    def _stop_rtp_sender(self):
        """Stop the RTP sender process."""
        logger.info("[RTP STOP] Stopping RTP sender...")
        logger.info("[RTP STOP] Current state: _rtp_proc={}, _rtp_active={}, _rtp_registered={}", 
                   self._rtp_proc is not None, self._rtp_active, 
                   getattr(self, '_rtp_registered', 'NOT_SET'))
        
        if self._rtp_proc:
            try:
                self._rtp_proc.stdin.close()
                self._rtp_proc.terminate()
                self._rtp_proc.wait(timeout=1)
                logger.info("[RTP STOP] ✅ RTP sender process terminated")
            except Exception as e:
                logger.warning("[RTP STOP] Error during graceful shutdown: {}", e)
                try:
                    self._rtp_proc.kill()
                    logger.info("[RTP STOP] RTP sender process killed")
                except Exception as e2:
                    logger.error("[RTP STOP] Error during force kill: {}", e2)
            finally:
                self._rtp_proc = None
                self._rtp_active = False
                # Reset registration flag so sender/add is called again on restart
                self._rtp_registered = False
                logger.info("[RTP STOP] ✅ RTP registration flag reset to False")
                logger.info("[RTP STOP] Final state: _rtp_proc=None, _rtp_active=False, _rtp_registered=False")
        else:
            logger.debug("[RTP STOP] No RTP process to stop")
    
    def trigger_rtp_stream(self):
        """Trigger RTP streaming for a duration after detection."""
        logger.info("[TRIGGER RTP] trigger_rtp_stream() called")
        logger.info("[TRIGGER RTP] Current state: _rtp_enabled={}, _rtp_active={}, _rtp_proc={}",
                   self._rtp_enabled, self._rtp_active, self._rtp_proc is not None)
        
        if not self._rtp_enabled:
            logger.debug("[TRIGGER RTP] RTP not enabled, skipping")
            return
        
        # Start sender if not active
        if not self._rtp_active or not self._rtp_proc:
            logger.info("[TRIGGER RTP] RTP not active, starting sender...")
            self._start_rtp_sender()
            logger.info("[TRIGGER RTP] After start: _rtp_active={}, _rtp_proc={}",
                       self._rtp_active, self._rtp_proc is not None)
        else:
            logger.info("[TRIGGER RTP] RTP already active, extending duration")
        
        # Reset the timer and reconnect counter (successful detection = reset)
        self._rtp_last_frame_time = time.time()
        if self._rtp_active and self._rtp_proc:
            self._rtp_reconnect_attempts = 0  # Reset on successful trigger
            logger.info("[TRIGGER RTP] ✅ RTP stream triggered (duration extended by {}s)",
                       self._rtp_stream_duration)
        else:
            logger.warning("[TRIGGER RTP] ❌ RTP stream trigger failed")
    
    def _check_rtp_health(self):
        """Check RTP stream health - restart if frozen."""
        if not self._rtp_active or not self._rtp_proc:
            return
        
        # Skip if we haven't started sending yet
        if self._rtp_last_successful_send == 0.0:
            return
        
        current_time = time.time()
        time_since_last_send = current_time - self._rtp_last_successful_send
        
        # Check if stream is frozen (no successful sends for too long)
        if time_since_last_send > self._rtp_freeze_timeout:
            logger.warning(
                "RTP stream frozen: no frames sent for {:.1f}s (timeout={}s). Restarting...",
                time_since_last_send, self._rtp_freeze_timeout
            )
            self._stop_rtp_sender()
            self._rtp_active = False
            
            # Attempt restart
            if self._rtp_reconnect_attempts < self._rtp_max_reconnect_attempts:
                self._rtp_reconnect_attempts += 1
                self._rtp_last_reconnect_time = current_time
                logger.info("RTP health check restart attempt {}/{}", 
                           self._rtp_reconnect_attempts, self._rtp_max_reconnect_attempts)
                self._start_rtp_sender()
    
    def _send_frame_to_rtp(self, frame):
        """Send a single frame to RTP output if streaming is active."""
        if not self._rtp_enabled or not self._rtp_active:
            return
        
        # Health check: detect frozen streams
        current_time = time.time()
        if self._rtp_last_successful_send > 0:
            if current_time - self._rtp_last_successful_send > self._rtp_health_check_interval:
                self._check_rtp_health()
        
        # Check if we should stop streaming (timeout)
        if current_time - self._rtp_last_frame_time > self._rtp_stream_duration:
            logger.info("RTP stream timeout, stopping sender")
            self._stop_rtp_sender()
            return
        
        if not self._rtp_proc:
            return
        
        try:
            # Check if process is still alive
            if self._rtp_proc.poll() is not None:
                rc = self._rtp_proc.returncode
                logger.warning("RTP sender died with code {}. Attempting reconnect...", rc)
                self._rtp_active = False
                self._rtp_proc = None
                
                # Attempt reconnect with exponential backoff
                if self._rtp_reconnect_attempts < self._rtp_max_reconnect_attempts:
                    current_time = time.time()
                    # Calculate exponential backoff delay
                    backoff_delay = self._rtp_reconnect_delay * (2 ** self._rtp_reconnect_attempts)
                    
                    # Check if enough time has passed since last reconnect attempt
                    if current_time - self._rtp_last_reconnect_time >= backoff_delay:
                        self._rtp_reconnect_attempts += 1
                        self._rtp_last_reconnect_time = current_time
                        logger.info("RTP reconnect attempt {}/{} (delay: {:.1f}s)", 
                                   self._rtp_reconnect_attempts, 
                                   self._rtp_max_reconnect_attempts,
                                   backoff_delay)
                        self._start_rtp_sender()
                    return
                else:
                    logger.error("RTP sender max reconnect attempts ({}) reached. Giving up.", 
                               self._rtp_max_reconnect_attempts)
                    return
            
            # Validate frame
            if frame is None or frame.size == 0:
                return
            
            # Ensure correct shape
            if frame.shape[0] != self.height or frame.shape[1] != self.width:
                logger.warning("Frame size mismatch: {}x{} expected {}x{}", 
                             frame.shape[1], frame.shape[0], self.width, self.height)
                return
            
            # Convert frame to bytes and send
            frame_bytes = frame.tobytes()
            self._rtp_proc.stdin.write(frame_bytes)
            self._rtp_proc.stdin.flush()
            
            # Update health check timestamp
            self._rtp_last_successful_send = time.time()
        except BrokenPipeError:
            logger.warning("RTP pipe broken, attempting reconnect...")
            self._rtp_proc = None
            self._rtp_active = False
            
            # Attempt reconnect
            if self._rtp_reconnect_attempts < self._rtp_max_reconnect_attempts:
                current_time = time.time()
                backoff_delay = self._rtp_reconnect_delay * (2 ** self._rtp_reconnect_attempts)
                
                if current_time - self._rtp_last_reconnect_time >= backoff_delay:
                    self._rtp_reconnect_attempts += 1
                    self._rtp_last_reconnect_time = current_time
                    logger.info("RTP reconnect attempt {}/{} after pipe break (delay: {:.1f}s)", 
                               self._rtp_reconnect_attempts, 
                               self._rtp_max_reconnect_attempts,
                               backoff_delay)
                    self._start_rtp_sender()
            else:
                logger.error("RTP sender max reconnect attempts reached after pipe break")
        except Exception as e:
            logger.error("Error sending frame to RTP: {}", e)
            self._rtp_active = False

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
