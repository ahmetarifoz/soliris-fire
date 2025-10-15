# Base image with CUDA 12.4 runtime for PyTorch CUDA wheels
FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04

# Avoid interactive apt
ENV DEBIAN_FRONTEND=noninteractive

# System dependencies: ffmpeg for ingest, and shared libs for OpenCV
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.11 python3.11-venv python3-pip \
    ffmpeg \
    libglib2.0-0 libgl1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Ensure python and pip refer to Python 3.11
RUN update-alternatives --install /usr/bin/python python /usr/bin/python3.11 1 && \
    update-alternatives --install /usr/bin/pip pip /usr/bin/pip3 1

WORKDIR /app

# Copy requirements first for layer caching
COPY requirements.txt ./

# Install Python dependencies (torch CUDA wheels via extra index url already in requirements)
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application
COPY . .

# Default config path; allow overriding at runtime with -e CONFIG_PATH=/app/config.yaml
ENV CONFIG_PATH=/app/config.yaml

# Docs: use NVIDIA Container Toolkit and expose GPU: docker run --gpus all
# Entrypoint runs the main loop
CMD ["python", "-m", "app.run"]
