FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 narrator \
    && useradd --uid 1000 --gid 1000 --create-home narrator \
    && mkdir -p /app /workspace/outputs \
    && chown -R narrator:narrator /app /workspace
WORKDIR /app
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu \
    && pip install --no-cache-dir pocket-tts==2.1.0 'psycopg[binary]>=3.2,<4'
COPY --chown=narrator:narrator engine/ ./engine/
USER narrator
ENTRYPOINT ["python", "-m", "engine.narration"]
