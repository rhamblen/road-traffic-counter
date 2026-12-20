# road-traffic-counter: FastAPI web app + YOLO vehicle counter (GPU).
FROM python:3.13-slim-trixie

# libglib for OpenCV; the opencv-python-headless wheel brings its own ffmpeg for RTSP
RUN apt-get update \
 && apt-get install -y --no-install-recommends libglib2.0-0t64 ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
# PyTorch with its own CUDA 12.8 runtime (Blackwell and Ampere GPUs); only the host's
# NVIDIA driver is needed, provided by the nvidia runtime in compose.
RUN pip install --no-cache-dir torch==2.11.* torchvision --index-url https://download.pytorch.org/whl/cu128
COPY requirements.txt .
# ultralytics pulls in full opencv-python (needs X11 libs); swap it for the headless build
RUN pip install --no-cache-dir -r requirements.txt \
 && pip uninstall -y opencv-python && pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless

# Bake the models in, so the container needs no internet at run time: the vehicle
# detector, and YOLOE prompt-free for finding wheels (wheelbase, ADR 0008)
RUN mkdir -p /srv/models && cd /srv/models \
 && YOLO_CONFIG_DIR=/tmp python -c "from ultralytics import YOLO; YOLO('yolo11m.pt'); YOLO('yoloe-11s-seg-pf.pt')" \
 && ls -la /srv/models/yolo11m.pt /srv/models/yoloe-11s-seg-pf.pt

COPY app ./app
RUN mkdir -p /data && chown -R 99:100 /data

# Stamped by CI so the web page footer shows the commit the image was built from
ARG APP_BUILD=""
ENV APP_BUILD=${APP_BUILD} \
    TC_DATA_DIR=/data \
    YOLO_MODEL=/srv/models/yolo11m.pt \
    YOLO_CONFIG_DIR=/tmp \
    YOLO_OFFLINE=1 \
    HOME=/tmp \
    PYTHONUNBUFFERED=1

# Unraid's nobody:users so files on shares stay editable
USER 99:100
VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=60s --timeout=10s --start-period=60s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=8)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers"]
