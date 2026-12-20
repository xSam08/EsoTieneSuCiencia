"""Real HTTP/PostgreSQL smoke test, run inside the renderer container."""
import json
from pathlib import Path
import shutil
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from engine.assets import AssetManager


def call(path, body=None, expected=200):
    req = Request("http://127.0.0.1:8000" + path,
                  data=json.dumps(body).encode() if body is not None else None,
                  headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=15) as response:
            status, result = response.status, json.load(response)
    except HTTPError as exc:
        status, result = exc.code, json.load(exc)
    assert status == expected, (path, status, result)
    return result


def main():
    manager = AssetManager.from_environment()
    slug = "smoke-" + uuid4().hex
    relative = "assets/library/" + slug
    folder = manager.files.root / relative
    folder.mkdir(parents=True)
    file1 = folder / "v001.svg"
    file2 = folder / "v002.svg"
    preview = folder / "preview.svg"
    alias = folder / "alias.svg"
    original = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>'
    file1.write_bytes(original)
    file2.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="2"/></svg>')
    preview.write_bytes(b"<svg/>")
    alias.write_bytes(original)
    payload = {"slug": slug, "name": "Synthetic smoke asset", "kind": "other", "tags": [slug],
               "storage_path": relative + "/v001.svg",
               "dependencies": [{"storage_path": relative + "/preview.svg", "purpose": "preview"}]}
    try:
        call("/health")
        registered = call("/assets", payload, 201)
        asset_id = registered["asset"]["id"]
        assert registered["version"]["version"] == 1
        url = f"/assets/{asset_id}"
        retry = call("/assets", payload)
        assert retry["version"]["id"] == registered["version"]["id"]
        assert call("/assets?tag=" + slug)["items"][0]["asset_id"] == asset_id
        assert call(url + "/validate")["valid"]
        version2 = {"storage_path": relative + "/v002.svg"}
        assert call(url + "/versions", version2, 201)["version"]["version"] == 2
        assert call(url + "/versions", version2)["version"]["version"] == 2
        assert len(call(url + "/versions")["items"]) == 2
        assert call("/assets?tag=" + slug)["items"][0]["version"] == 2
        file1.write_bytes(b"modified")
        assert not call(url + "/versions/1/validate")["valid"]
        call(url + "/versions", {"storage_path": relative + "/v001.svg"}, 409)
        file1.write_bytes(original)
        preview.unlink()
        assert not call(url + "/versions/1/validate")["valid"]
        preview.write_bytes(b"<svg/>")
        assert call(url + "/versions/1/validate")["valid"]
        duplicate = call(url + "/versions", {"storage_path": relative + "/alias.svg"}, 201)
        assert relative + "/v001.svg" in duplicate["version"]["same_content_paths"]
        call(url + "/versions", {"storage_path": "assets/library/../invalid.svg"}, 400)
        call(url + "/archive", {})
        assert call("/assets?tag=" + slug)["items"] == []
        assert call(url + "/versions/1/validate")["valid"]
        call(url + "/versions", {"storage_path": relative + "/v002.svg"}, 409)
        print("Asset manager integration smoke test passed")
    finally:
        # Only synthetic rows created under this random slug/path are removed.
        with manager.connect() as conn:
            conn.execute("""
                DELETE FROM production.asset_version_files WHERE asset_version_id IN (
                    SELECT v.id FROM production.asset_versions v JOIN production.assets a ON a.id = v.asset_id
                    WHERE a.slug = %s)
            """, (slug,))
            conn.execute("""
                DELETE FROM production.asset_versions WHERE asset_id IN
                    (SELECT id FROM production.assets WHERE slug = %s)
            """, (slug,))
            conn.execute("DELETE FROM production.assets WHERE slug = %s", (slug,))
            conn.execute("DELETE FROM production.media_files WHERE strpos(storage_path, %s) = 1", (relative + "/",))
        shutil.rmtree(folder)


if __name__ == "__main__":
    main()
