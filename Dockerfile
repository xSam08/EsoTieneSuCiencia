FROM debian:trixie-slim AS recognition
RUN apt-get update && apt-get install -y --no-install-recommends python3-pip ca-certificates curl unzip \
    && python3 -m pip install --no-cache-dir --target /opt/recognition vosk==0.3.45 \
    && curl -fsSL --retry 3 https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip -o /tmp/es.zip \
    && echo "09b239888f633ef2f0b4e09736e3d9936acfd810bc65d53fad45261762c6511f  /tmp/es.zip" | sha256sum -c - \
    && unzip -q /tmp/es.zip -d /opt/recognition

FROM debian:trixie-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       blender ffmpeg python3 python3-psycopg libpq5 ca-certificates tzdata \
       fonts-dejavu-core python3-pil libgl1 libegl1 libgl1-mesa-dri \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 renderer \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/sh renderer \
    && mkdir -p /app /workspace/assets /workspace/episodes /workspace/outputs \
    && chown -R renderer:renderer /app /workspace

WORKDIR /app
COPY --from=recognition /opt/recognition /opt/recognition
RUN PYTHONPATH=/opt/recognition python3 -c "import vosk; vosk.Model('/opt/recognition/vosk-model-small-es-0.42')"
COPY --chown=renderer:renderer engine/ ./engine/
COPY --chown=renderer:renderer tests/ ./tests/
COPY --chmod=755 entry-point.sh /usr/local/bin/entry-point.sh

USER renderer
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/entry-point.sh"]
CMD ["python3", "-m", "engine.server"]
