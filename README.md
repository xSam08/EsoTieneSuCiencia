# Eso Tiene Su Ciencia

Local, modular infrastructure for producing original Colombian Spanish
explainers about engineering, science, technology and everyday curiosities.

**«¡Eso tiene su ciencia, parce!»** — Lo extraordinario detrás de lo cotidiano.

This initial foundation contains **no episodes,
scripts, voice tracks, models or production workflows**.

## Quick start

Install Docker Desktop with the WSL 2 engine on Windows, then run from the
repository root:

```powershell
docker compose up --build
```

Open http://localhost:5680 and complete the n8n owner account setup on the
first launch. The alternate host port avoids the default n8n port 5678 often
used by BarberKing. No Python, Blender or FFmpeg host installation is required.

Optional: copy `.env.example` to `.env` before the first launch to change
local passwords, n8n version or host port. The defaults are for isolated
local development only. Change passwords before making the instance
accessible outside localhost. Do not reuse credentials from BarberKing.

```powershell
docker compose ps
docker compose logs -f renderer
docker compose exec n8n node -e "fetch('http://renderer:8000/health').then(r=>r.json()).then(console.log)"
docker compose down
```

The PostgreSQL connection for future n8n project-data nodes uses host
`postgres`, port `5432`, database and username `cp_app`, and the configured
`APP_DB_PASSWORD`. n8n itself owns its separate `cp_n8n` database.
Neither PostgreSQL nor the renderer is published to the host.

## Architecture

- **n8n:** orchestrates future production workflows. Version 2.47.7 by default.
- **PostgreSQL 15:** persists n8n metadata and provides an isolated application
  database for the episode and reusable asset catalog.
- **Renderer:** Python, Blender and FFmpeg on Debian Trixie, which packages
  Blender 4.3.2. The entry point checks the tools and workspace before starting
  an internal HTTP API for the asset catalog, episode planning and health. No job-execution
  route is implemented yet.

The baseline uses software graphics and does not assume GPU passthrough.
GPU-accelerated rendering on Docker Desktop/WSL 2 requires a separate
validated configuration. The first build downloads images and packages.

## Project layout

```text
compose.yaml            Container orchestration
Dockerfile              Local production image
entry-point.sh          Renderer startup checks
docker/postgres/        Database bootstrap
database/               Versioned application migrations and smoke test
engine/                 Shared production engine
assets/                 Reusable production assets (local library ignored by Git)
episodes/               Future episode source files
outputs/                Generated media (ignored by Git)
workflows/              Exported n8n workflows (no credentials)
tests/                  Infrastructure tests
docs/                   Production roadmap and editorial guidance
```

The project uses a separate Compose name, private networks and named
volumes. Stopping with `docker compose down` preserves data; deleting
volumes would remove database and n8n state. PostgreSQL's initialization
script runs only for a new volume; changing the initial passwords later
requires a database password migration.

## Voice audition

An optional, explicitly online voice comparison and approved-script narration are available through disposable
Compose services. See [Narration](docs/NARRATION.md). It does not run automatically.

## Development

```powershell
docker compose config
docker compose exec renderer python3 -m engine.health
```

The database catalog is applied automatically by the one-shot migration service.
An exited (0) migrations container is expected. See [Database design](database/README.md).

See the [production roadmap](docs/ROADMAP.md) for implementation phases and
acceptance gates. See the [Asset Manager API](docs/ASSET_MANAGER.md) for
registration, versioning and validation. See the [Episode Planning API](docs/EPISODE_PLANNING.md) for research, scripts, shot planning and review. See the
[editorial guide](docs/EDITORIAL.md) for the original brand and narration rules. Add MCP access only when explicitly configured.
Do not mount the Docker socket or expose arbitrary shell execution.

Code, documentation and conventional commit messages are in English.
Audiovisual content and narration will be in Colombian Spanish.

## Local narrator (experimental phase 3.3)

The owner's approved PocketTTS voice profiles are private files, not
repository assets. Use the isolated, offline `narration-local` worker as
described in [Narration](docs/NARRATION.md); the default stack does not install
or run it automatically.

## Motion graphics (phase 4 preview)

Render the original silent 12-second vertical gear demonstration:

```powershell
docker compose exec renderer python3 -m engine.motion
```

See [Motion graphics](docs/MOTION_GRAPHICS.md) for the proposed visual style,
reusable drawing primitives and review checklist. No narration or database
changes are needed for this visual-only proof.
