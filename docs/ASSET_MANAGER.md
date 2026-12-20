# Asset manager

The renderer hosts the internal catalog API at `http://renderer:8000`.
It connects directly to `cp_app` using Psycopg 3 on the private database
network. No host port is published; only trusted internal services should
call this API. It does not accept file uploads or arbitrary filesystem paths.

## Storage contract

1. Generate or place an original/licensed resource inside
   `assets/library/`, e.g. `assets/library/models/wheel/v001/wheel.blend`.
2. Store dependencies beside it or in another registered library subdirectory.
3. Call the API with a project-relative POSIX path. Use lowercase ASCII paths
   without spaces. Never overwrite registered files; use a new filename for
   changes.
4. The engine reads the file, computes SHA-256, records size and media type,
   and commits its catalog/version rows in one PostgreSQL transaction.
5. Retry the same request without duplicating records; identical content at
   different registered paths is identified, but never silently moved,
   deleted or merged. Different Blender data-blocks can share one file.
6. The API validates file presence, checksum and dependencies. It does not
   inspect Blender data-block contents or validate actual media formats yet;
   media type is inferred from extension. Provide correct selectors and pack
   textures or register dependencies. File changes after registration are
   detected during explicit validation; the filesystem is not transactional.
7. The asset manager stores metadata for 2D and 3D, but does not generate
   animation or watch folders automatically. Future generation workers must
   call registration on successful file creation.

## HTTP contract

| Method | Path | Result |
|---|---|---|
| GET | /health | Tool and database readiness |
| GET | /assets | Latest ready non-archived versions |
| POST | /assets | Register asset and first version |
| GET | /assets/{id} | Logical asset, including archived records |
| GET | /assets/{id}/versions | All versions and dependencies |
| GET | /assets/{id}/versions/{number} | Exact version |
| POST | /assets/{id}/versions | Append revision |
| GET | /assets/{id}/validate | Validate latest ready revision |
| GET | /assets/{id}/versions/{number}/validate | Validate exact revision |
| POST | /assets/{id}/archive | Archive logical asset (body: empty JSON object) |

Search supports `q` (literal, case-insensitive), `kind`, repeated `tag`
filters (all required), `limit` (1–100) and `offset`. Registration returns
201 for new versions, 200 for identical requests, 409 for conflicting
identities or altered registered paths, 404 for missing files, and 400 for
invalid input. Validation returns 200 with an explicit `valid` boolean and
per-file results, including missing or modified files. Archiving excludes an
asset from search without deleting historical references or physical files.

Example n8n HTTP Request JSON for an existing 3D file:

```json
{
  "slug": "motorcycle-wheel",
  "name": "Motorcycle wheel",
  "kind": "model",
  "tags": ["motorcycle", "mechanics"],
  "storage_path": "assets/library/models/wheel/v001/wheel.blend",
  "blender_datablock_type": "collection",
  "blender_datablock_name": "Wheel",
  "metadata": {"style": "low-poly"},
  "dependencies": []
}
```

For a vector illustration, use the actual `.svg` location, select a
suitable catalog kind such as `other` or `environment`, and omit the Blender
selector. A new revision request accepts `storage_path`, optional Blender
selector, `metadata`, and `dependencies` only. The asset ID is in the URL;
the version counter is assigned under an asset row lock.

The returned version includes `id` (asset_version_id), `version`, path,
SHA-256, selector, metadata, dependencies and `same_content_paths` (up to 100
other registered paths with the same checksum). Pin the version ID in
`scene_assets` instead of reselecting the latest version for old scenes.

## Verification

Run from the project root on Windows:

```powershell
docker compose up -d --build
docker compose ps -a
docker compose exec renderer python3 -m unittest discover -s tests -v
docker compose exec renderer python3 -m tests.integration_asset_manager
docker compose exec n8n node -e "fetch('http://renderer:8000/assets').then(r=>r.json()).then(console.log)"
```

The integration smoke test creates uniquely named synthetic SVG files and
catalog records, tests registration, repeated requests, versioning, search,
integrity, duplicate content and archival, then removes only its own test
records and files. If interrupted, a uniquely named smoke directory may
remain. Never delete production assets to clean up test data.
