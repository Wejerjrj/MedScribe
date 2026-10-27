# ---- Étape 1 : construction des dépendances ----
FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- Étape 2 : image finale, minimale et non-root ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Pas de paquet système ffmpeg (étape 5.2) : faster-whisper décode l'audio du navigateur (WebM/OGG/MP4) avec PyAV,
# qui embarque ses propres bibliothèques FFmpeg (tests/test_image_docker.py).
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
# Le 1er démarrage ne charge pas Whisper (chargement à la 1re transcription) : start-period court suffisant.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
# Applique les migrations puis démarre l'API
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]