import hashlib
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from engine.assets import AssetError, AssetFiles, parse_asset, parse_version
from engine.server import create_server


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.library = self.root / "assets/library"
        self.library.mkdir(parents=True)
        self.files = AssetFiles(self.root)
        (self.library / "a.svg").write_bytes(b"<svg/>")

    def test_hash_and_media_type(self):
        file = self.files.inspect("assets/library/a.svg")
        self.assertEqual(file.sha256, hashlib.sha256(b"<svg/>").hexdigest())
        self.assertEqual(file.size_bytes, 6)
        self.assertEqual(file.media_type, "image/svg+xml")

    def test_reject_unsafe_paths(self):
        for path in ("../a.svg", "/etc/passwd", "assets/library/../a.svg",
                     "assets/library//a.svg", "assets/library/A.svg", "assets\\library\\a.svg"):
            with self.subTest(path=path), self.assertRaises(AssetError):
                self.files.inspect(path)

    def test_missing_and_symlink(self):
        with self.assertRaises(AssetError) as cm:
            self.files.inspect("assets/library/missing.svg")
        self.assertEqual(cm.exception.status, 404)
        (self.library / "link.svg").symlink_to(self.library / "a.svg")
        with self.assertRaises(AssetError):
            self.files.inspect("assets/library/link.svg")

    def test_dependency_and_blender_selector(self):
        with self.assertRaises(AssetError):
            parse_version({"storage_path": "assets/library/a.svg",
                           "blender_datablock_type": "object", "blender_datablock_name": "Cube"}, self.files)
        with self.assertRaises(AssetError):
            parse_version({"storage_path": "assets/library/a.svg", "dependencies": [
                {"storage_path": "assets/library/a.svg", "purpose": "texture"}]}, self.files)
        (self.library / "b.blend").write_bytes(b"fixture, not a blend")
        parsed = parse_version({"storage_path": "assets/library/b.blend",
                                "blender_datablock_type": "collection", "blender_datablock_name": "Motor",
                                "dependencies": [{"storage_path": "assets/library/a.svg", "purpose": "preview"}]}, self.files)
        self.assertEqual(parsed[1:3], ("collection", "Motor"))
        self.assertEqual(parsed[-1][0][1], "preview")

    def test_identity(self):
        identity = parse_asset({"slug": "sample-model", "name": " Sample ", "kind": "model",
                                "storage_path": "assets/library/a.svg", "tags": ["Tools", "tools"]})
        self.assertEqual(identity, ("sample-model", "Sample", "model", "", ["tools"]))
        with self.assertRaises(AssetError):
            parse_asset({"slug": "bad space", "name": "X", "kind": "model", "storage_path": "a"})


class FakeManager:
    def ready(self):
        pass

    def register(self, payload):
        return True, {"asset": {"id": 1}, "version": {"version": 1}}

    def search(self, *args):
        return [{"args": list(args)}]

    def get(self, asset):
        return {"id": asset}

    def versions(self, asset):
        return [{"version": 1}]

    def validate(self, asset, version):
        return {"asset_id": asset, "valid": True, "version": version}

    def archive(self, asset):
        return {"id": asset, "archived_at": "now"}

    def add_version(self, asset, payload):
        return False, {"asset": {"id": asset}, "version": {"version": 2}}


class APITests(unittest.TestCase):
    def setUp(self):
        self.server = create_server({"status": "ready"}, "127.0.0.1", 0, FakeManager())
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.root = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None):
        req = Request(self.root + path, data=json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            return exc.code, json.load(exc)

    def test_routes(self):
        self.assertEqual(self.call("/assets", {})[0], 201)
        self.assertEqual(self.call("/assets/1")[1]["id"], 1)
        self.assertEqual(self.call("/assets/1/versions", {})[0], 200)
        self.assertEqual(self.call("/assets/1/versions")[1]["items"], [{"version": 1}])
        self.assertEqual(self.call("/assets/1/versions/1")[1]["version"], 1)
        self.assertEqual(self.call("/assets/1/versions/3")[0], 404)
        self.assertEqual(self.call("/assets/1/versions/2/validate")[1]["version"], 2)
        self.assertEqual(self.call("/assets/1/archive", {})[0], 200)
        self.assertEqual(self.call("/assets/1/archive", {"x": 1})[0], 400)

    def test_filters(self):
        self.assertEqual(self.call("/assets?q=car&tag=a&tag=b&limit=5")[1]["items"][0]["args"],
                         ["car", None, ["a", "b"], 5, 0])
        self.assertEqual(self.call("/assets?limit=999")[0], 400)
        self.assertEqual(self.call("/assets?foo=bar")[0], 400)
        self.assertEqual(self.call("/assets?limit=2&limit=3")[0], 400)
        self.assertEqual(self.call("/assets/9999999999999999999")[0], 400)
