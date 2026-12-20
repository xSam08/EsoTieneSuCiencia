# Reusable asset library

Keep locally generated or licensed media in `assets/library/` (ignored by Git).
Use immutable versioned filenames, for example:
`assets/library/models/motorcycle/v001/motorcycle.blend`.

The project root on Windows is not stored in the database. Store relative POSIX
paths, so the same file resolves under `/workspace` inside the renderer.
Use lowercase ASCII path segments without spaces. Do not overwrite registered
files; create a new version instead. Back up the library together with cp_app.
Pack textures into Blender files or register their dependencies separately.
Never commit third-party or generated media without a deliberate rights review.

See the [Asset Manager API](../docs/ASSET_MANAGER.md) for registration and reuse,
and [Database design](../database/README.md) for the catalog schema.
