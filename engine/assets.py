"""Reusable asset catalog. Files stay in the local workspace."""
from dataclasses import dataclass
import hashlib
import mimetypes
import os
from pathlib import Path
import re
import stat

KINDS = frozenset({
    "model", "character", "material", "texture", "sound", "music", "rig",
    "animation", "environment", "other",
})
DATABLOCKS = frozenset({"object", "collection", "material", "node_group", "action", "world"})
PATH_PATTERN = re.compile(r"assets/library/[a-z0-9_-][a-z0-9._-]*(?:/[a-z0-9_-][a-z0-9._-]*)*")
SLUG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MEDIA_TYPES = {".blend": "application/x-blender", ".glb": "model/gltf-binary",
               ".gltf": "model/gltf+json", ".svg": "image/svg+xml"}


class AssetError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


def invalid(message):
    return AssetError(400, "invalid_request", message)


def not_found(message):
    return AssetError(404, "not_found", message)


def conflict(message):
    return AssetError(409, "conflict", message)


def string(value, field, limit=250, optional=False):
    if not isinstance(value, str) or "\x00" in value or len(value) > limit or (not optional and not value.strip()):
        raise invalid(f"Invalid {field}")
    return value.strip()


def keys(payload, allowed, required=()):
    if not isinstance(payload, dict) or set(payload) - set(allowed) or set(required) - set(payload):
        raise invalid("Unexpected or missing request fields")


@dataclass(frozen=True)
class FileInfo:
    storage_path: str
    sha256: str
    size_bytes: int
    media_type: str


class AssetFiles:
    path_pattern = PATH_PATTERN
    path_label = "assets/library/"

    def __init__(self, root):
        self.root = Path(root).resolve()

    def inspect(self, relative_path):
        if not isinstance(relative_path, str) or len(relative_path) > 1024 or not self.path_pattern.fullmatch(relative_path):
            raise invalid(f"Path must be lowercase and relative to {self.path_label}")
        path = self.root / relative_path
        # Reject symlinks at every level rather than following them outside the library.
        current = self.root
        for component in Path(relative_path).parts:
            current /= component
            if current.is_symlink():
                raise invalid("Symbolic links are not permitted")
        try:
            if not path.resolve(strict=True).is_relative_to(self.root):
                raise invalid("Path is outside the workspace")
            before = path.stat()
            if not stat.S_ISREG(before.st_mode):
                raise invalid("Asset path must refer to a regular file")
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
                after = os.fstat(stream.fileno())
            final = path.stat()
            signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            if signature(before) != signature(after) or signature(after) != signature(final):
                raise conflict("File changed during validation")
        except FileNotFoundError as exc:
            raise not_found("Asset file does not exist") from exc
        except OSError as exc:
            raise invalid("Unable to read the asset file") from exc
        media_type = MEDIA_TYPES.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileInfo(relative_path, digest.hexdigest(), after.st_size, media_type)


VERSION_KEYS = {"storage_path", "blender_datablock_type", "blender_datablock_name", "metadata", "dependencies"}
ASSET_KEYS = {"slug", "name", "kind", "description", "tags"}


def parse_version(payload, files):
    keys(payload, VERSION_KEYS, {"storage_path"})
    primary = files.inspect(payload["storage_path"])
    datablock_type = payload.get("blender_datablock_type")
    datablock_name = payload.get("blender_datablock_name")
    if datablock_type is not None or datablock_name is not None:
        if not isinstance(datablock_type, str) or datablock_type not in DATABLOCKS or not primary.storage_path.endswith(".blend"):
            raise invalid("A Blender selector requires a .blend file and a supported data-block type")
        datablock_name = string(datablock_name, "blender_datablock_name")
    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise invalid("metadata must be an object")
    dependencies = payload.get("dependencies", [])
    if not isinstance(dependencies, list) or len(dependencies) > 64:
        raise invalid("dependencies must be a list of at most 64 items")
    inspected = []
    seen = set()
    for dep in dependencies:
        keys(dep, {"storage_path", "purpose"}, {"storage_path", "purpose"})
        file = files.inspect(dep["storage_path"])
        purpose = string(dep["purpose"], "purpose")
        key = (file.storage_path, purpose)
        if key in seen or file.storage_path == primary.storage_path:
            raise invalid("Duplicate dependency or primary file repeated")
        seen.add(key)
        inspected.append((file, purpose))
    return primary, datablock_type, datablock_name, metadata, inspected


def parse_asset(payload):
    keys(payload, ASSET_KEYS | VERSION_KEYS, {"slug", "name", "kind", "storage_path"})
    slug = string(payload["slug"], "slug", 100)
    if not SLUG_PATTERN.fullmatch(slug):
        raise invalid("slug must be lowercase kebab-case")
    kind = string(payload["kind"], "kind")
    if kind not in KINDS:
        raise invalid("Unsupported asset kind")
    tags = payload.get("tags", [])
    if not isinstance(tags, list) or len(tags) > 64:
        raise invalid("tags must be a list of at most 64 strings")
    tags = sorted({string(tag, "tag", 64).lower() for tag in tags})
    return (slug, string(payload["name"], "name"), kind,
            string(payload.get("description", ""), "description", 2000, True), tags)


class AssetManager:
    def __init__(self, files, connect):
        self.files, self.connect = files, connect

    @classmethod
    def from_environment(cls):
        import psycopg
        from psycopg.rows import dict_row

        def connect():
            return psycopg.connect(
                host=os.environ.get("PGHOST", "postgres"),
                port=os.environ.get("PGPORT", "5432"),
                dbname=os.environ.get("PGDATABASE", "cp_app"),
                user=os.environ.get("PGUSER", "cp_app"),
                password=os.environ["PGPASSWORD"],
                connect_timeout=5,
                row_factory=dict_row,
            )
        return cls(AssetFiles(os.environ.get("WORKSPACE_ROOT", "/workspace")), connect)

    def ready(self):
        with self.connect() as conn:
            conn.execute("SELECT 1 FROM production.available_assets LIMIT 0")

    def _file(self, conn, file):
        row = conn.execute("""
            INSERT INTO production.media_files (storage_path, sha256, size_bytes, media_type)
            VALUES (%s, %s, %s, %s) ON CONFLICT (storage_path) DO NOTHING
            RETURNING id, sha256, size_bytes, media_type
        """, (file.storage_path, file.sha256, file.size_bytes, file.media_type)).fetchone()
        if row is None:
            row = conn.execute("""
                SELECT id, sha256, size_bytes, media_type FROM production.media_files
                WHERE storage_path = %s
            """, (file.storage_path,)).fetchone()
        if row is None or (row["sha256"], row["size_bytes"]) != (file.sha256, file.size_bytes):
            raise conflict("A registered path has changed; use a new versioned filename")
        return row["id"]

    def _asset(self, conn, asset_id, lock=False):
        sql = "SELECT * FROM production.assets WHERE id = %s"
        row = conn.execute(sql + (" FOR UPDATE" if lock else ""), (asset_id,)).fetchone()
        if row is None:
            raise not_found("Asset not found")
        return row

    def _versions(self, conn, asset_id):
        rows = conn.execute("""
            SELECT v.*, f.storage_path, f.sha256, f.size_bytes, f.media_type
            FROM production.asset_versions v
            JOIN production.media_files f ON f.id = v.file_id
            WHERE v.asset_id = %s ORDER BY v.version
        """, (asset_id,)).fetchall()
        for row in rows:
            row["same_content_paths"] = [item["storage_path"] for item in conn.execute("""
                SELECT storage_path FROM production.media_files
                WHERE sha256 = %s AND storage_path <> %s ORDER BY storage_path LIMIT 100
            """, (row["sha256"], row["storage_path"])).fetchall()]
            row["dependencies"] = conn.execute("""
                SELECT f.id AS file_id, f.storage_path, f.sha256, f.size_bytes, f.media_type, d.purpose
                FROM production.asset_version_files d
                JOIN production.media_files f ON f.id = d.file_id
                WHERE d.asset_version_id = %s ORDER BY f.storage_path, d.purpose
            """, (row["id"],)).fetchall()
        return rows

    def _register_version(self, conn, asset, parsed, first_only=False):
        from psycopg.types.json import Jsonb
        if asset["archived_at"] is not None:
            raise conflict("Asset is archived")
        primary, block_type, block_name, metadata, dependencies = parsed
        # Register all paths in a consistent order to reduce lock contention.
        all_files = {f.storage_path: f for f, _ in dependencies}
        all_files[primary.storage_path] = primary
        ids = {path: self._file(conn, all_files[path]) for path in sorted(all_files)}
        file_id = ids[primary.storage_path]
        dep_ids = sorted((ids[f.storage_path], purpose) for f, purpose in dependencies)
        versions = self._versions(conn, asset["id"])
        for version in versions:
            current_deps = sorted((dep["file_id"], dep["purpose"]) for dep in version["dependencies"])
            if (version["file_id"], version["blender_datablock_type"], version["blender_datablock_name"],
                version["metadata"], current_deps) == (file_id, block_type, block_name, metadata, dep_ids):
                if version["status"] != "ready":
                    raise conflict("Matching version is not ready")
                return False, version
        if first_only and versions:
            raise conflict("Asset already exists; use the versions endpoint")
        version_number = max((v["version"] for v in versions), default=0) + 1
        row = conn.execute("""
            INSERT INTO production.asset_versions
                (asset_id, version, file_id, status, blender_datablock_type, blender_datablock_name, metadata)
            VALUES (%s, %s, %s, 'ready', %s, %s, %s) RETURNING id
        """, (asset["id"], version_number, file_id, block_type, block_name, Jsonb(metadata))).fetchone()
        for dep_id, purpose in dep_ids:
            conn.execute("""
                INSERT INTO production.asset_version_files (asset_version_id, file_id, purpose)
                VALUES (%s, %s, %s)
            """, (row["id"], dep_id, purpose))
        return True, self._versions(conn, asset["id"])[-1]

    def register(self, payload):
        identity = parse_asset(payload)
        parsed = parse_version({k: v for k, v in payload.items() if k in VERSION_KEYS}, self.files)
        with self.connect() as conn:
            conn.execute("""
                INSERT INTO production.assets (slug, name, kind, description, tags)
                VALUES (%s, %s, %s, %s, %s) ON CONFLICT (slug) DO NOTHING
            """, identity)
            asset = conn.execute("SELECT * FROM production.assets WHERE slug = %s FOR UPDATE", (identity[0],)).fetchone()
            if tuple(asset[k] for k in ("slug", "name", "kind", "description", "tags")) != identity:
                raise conflict("Asset slug already belongs to a different identity")
            created, version = self._register_version(conn, asset, parsed, first_only=True)
            return created, {"asset": asset, "version": version}

    def add_version(self, asset_id, payload):
        parsed = parse_version(payload, self.files)
        with self.connect() as conn:
            asset = self._asset(conn, asset_id, lock=True)
            created, version = self._register_version(conn, asset, parsed)
            return created, {"asset": asset, "version": version}

    def search(self, query="", kind=None, tags=(), limit=50, offset=0):
        if kind is not None and kind not in KINDS:
            raise invalid("Unsupported asset kind")
        if len(query) > 250 or len(tags) > 64 or any(not t or len(t) > 64 for t in tags):
            raise invalid("Invalid search filters")
        clauses, values = [], []
        if query:
            clauses.append("(strpos(lower(name), lower(%s)) > 0 OR strpos(slug, lower(%s)) > 0 OR strpos(lower(description), lower(%s)) > 0)")
            values.extend([query] * 3)
        if kind:
            clauses.append("kind = %s")
            values.append(kind)
        if tags:
            clauses.append("tags @> %s::text[]")
            values.append([tag.lower() for tag in tags])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connect() as conn:
            return conn.execute("SELECT * FROM production.available_assets" + where +
                                " ORDER BY asset_id LIMIT %s OFFSET %s", (*values, limit, offset)).fetchall()

    def get(self, asset_id):
        with self.connect() as conn:
            return self._asset(conn, asset_id)

    def versions(self, asset_id):
        with self.connect() as conn:
            self._asset(conn, asset_id)
            return self._versions(conn, asset_id)

    def archive(self, asset_id):
        with self.connect() as conn:
            self._asset(conn, asset_id, lock=True)
            return conn.execute("""
                UPDATE production.assets SET archived_at = COALESCE(archived_at, now())
                WHERE id = %s RETURNING *
            """, (asset_id,)).fetchone()

    def validate(self, asset_id, version_number=None):
        versions = self.versions(asset_id)
        candidates = [v for v in versions if v["version"] == version_number] if version_number is not None else [
            v for v in versions if v["status"] == "ready"]
        if not candidates:
            raise not_found("Asset version not found")
        version = candidates[-1]
        checks = []
        for expected in [version, *version["dependencies"]]:
            try:
                actual = self.files.inspect(expected["storage_path"])
                valid = (actual.sha256, actual.size_bytes) == (expected["sha256"], expected["size_bytes"])
                checks.append({"storage_path": expected["storage_path"], "valid": valid,
                               "reason": None if valid else "checksum_mismatch"})
            except AssetError as exc:
                checks.append({"storage_path": expected["storage_path"], "valid": False, "reason": exc.code})
        return {"asset_id": asset_id, "version": version["version"],
                "valid": all(check["valid"] for check in checks), "files": checks}
