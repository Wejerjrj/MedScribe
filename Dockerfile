# ---- Stage 1: build the dependencies ----
FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- Stage 2: final image, minimal and non-root ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# No ffmpeg system package (step 5.2): faster-whisper decodes the browser audio (WebM/OGG/MP4) with PyAV,
# which ships its own FFmpeg libraries (tests/test_image_docker.py).
RUN useradd --create-home --uid 10001 medscribe \
 && mkdir -p /home/medscribe/.cache/whisper /home/medscribe/audio-tmp /home/medscribe/medicaments /home/medscribe/exports \
 && chown -R medscribe:medscribe /home/medscribe/.cache /home/medscribe/audio-tmp /home/medscribe/medicaments \
    /home/medscribe/exports
WORKDIR /app
COPY --from=builder /install /usr/local
COPY --chown=medscribe:medscribe app ./app
COPY --chown=medscribe:medscribe migrations ./migrations
COPY --chown=medscribe:medscribe alembic.ini .
USER medscribe
EXPOSE 8000
# The first start does not load Whisper (it loads at the first transcription): a short start-period is enough.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
# Apply the migrations, then start the API
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]