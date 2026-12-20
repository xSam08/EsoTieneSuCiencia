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
COPY --chown=renderer:renderer engine/ ./engine/
COPY --chown=renderer:renderer tests/ ./tests/
COPY --chmod=755 entry-point.sh /usr/local/bin/entry-point.sh

USER renderer
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/entry-point.sh"]
CMD ["python3", "-m", "engine.server"]
