# Production database

PostgreSQL 15, database and owner `cp_app`, schema `production`.
n8n's own database remains untouched.

## Migrations

`docker compose up --build` builds the migration image, runs pending SQL after
PostgreSQL is healthy, then starts n8n. The migration container is a one-shot
task; an exited (0) state is expected. Check `docker compose logs migrations`.

Migration files have fixed-width sequential names. Never edit an applied
migration; append a new one. The runner holds a session advisory lock, checks
SHA-256 against `production.schema_migrations`, and applies each file and its
ledger entry in a single transaction. A failure stops startup. Existing
volumes do not need to be removed. Do not use `docker compose down -v`.

## Data model

```mermaid
erDiagram
    episodes ||--o{ scripts : versions
    episodes ||--o{ episode_status_history : tracks
    scripts ||--o{ scenes : contains
    assets ||--o{ asset_versions : versions
    media_files ||--o{ asset_versions : primary_file
    asset_versions ||--o{ asset_version_files : dependencies
    media_files ||--o{ asset_version_files : file
    scenes ||--o{ scene_assets : uses
    asset_versions ||--o{ scene_assets : pinned_version
    scenes ||--o{ voiceovers : versions
    media_files ||--o{ voiceovers : audio
    scripts ||--o{ render_jobs : renders
    scenes o|--o{ render_jobs : optional_target
    render_jobs ||--o{ artifacts : produces
    media_files ||--o{ artifacts : file
    artifacts ||--o{ publications : publishing
```

## Asset reuse contract

- `media_files`: physical project-relative path, SHA-256, byte size and media
  type. The file's bytes live on disk, not in PostgreSQL. Paths may be under
  assets, episodes or outputs; use assets/library for reusable items.
- `assets`: a stable logical identity, category, searchable name and tags.
- `asset_versions`: a specific revision pointing at a registered primary
  file; optionally identifies an object, collection, material or other
  supported Blender data-block inside a .blend. Many assets can share a file.
- `asset_version_files`: additional files such as textures and linked libraries.
- `scene_assets`: pins a specific version for a named scene instance; the
  same version may be used in many scenes or multiple times in one scene.
- `available_assets`: latest ready revision per non-archived asset.

The [Asset Manager API](../docs/ASSET_MANAGER.md) validates file existence,
resolves paths beneath the workspace (including symlink checks), calculates
digests and sizes, and records ready revisions after file validation. Database constraints validate
the metadata format, not filesystem existence. The registration and renderer
must treat registered paths and revision contents as immutable; the database
does not currently enforce all lifecycle transitions. Use a new path/version
rather than editing an existing file in place. Archive instead of deleting
assets used by existing scenes. Back up the physical files and database
together; the catalog is not a media backup.

For example, find a reusable motorcycle asset without duplicating the file:

```sql
SELECT slug, asset_version_id, storage_path, blender_datablock_name
FROM production.available_assets
WHERE kind = 'model' AND tags @> ARRAY['motorcycle'];
```

The renderer resolves a path like
`assets/library/models/motorcycle/v001/motorcycle.blend` under `/workspace`,
regardless of the host's Windows folder name. No episode or asset is seeded.

## Production records

Scripts and scenes are version-aware. The [Episode Planning API](../docs/EPISODE_PLANNING.md) persists research references, source-linked script revisions, scene plans, explicit reviews and draft pronunciation candidates. Scene durations are stored as integer
milliseconds: 3000–5000 is the editorial target, not a hard limit, to allow
exceptions and later audio alignment. Render jobs support scene rendering and
episode assembly. Job retries, leases, rendering APIs and actual n8n workflows are future implementation steps.

## Smoke test

After starting the stack:

```powershell
docker compose run --rm --no-deps --entrypoint psql migrations -X -v ON_ERROR_STOP=1 -f /migrations/tests/catalog_smoke.sql
docker compose run --rm --no-deps migrations
```

The smoke test uses synthetic rows and rolls back. Identity sequence gaps are
normal even after rollback. The second command verifies migration reexecution
skips already applied files with matching checksums.
