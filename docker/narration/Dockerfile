FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 narrator \
    && useradd --uid 1000 --gid 1000 --create-home narrator \
    && mkdir -p /app /workspace/outputs \
    && chown -R narrator:narrator /app /workspace
WORKDIR /app
COPY docker/narration/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY --chown=narrator:narrator engine/ ./engine/
USER narrator
ENTRYPOINT ["python", "-m", "engine.voice_preview"]
