import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from engine import balloon
from engine.assets import AssetFiles
from engine.motion import FPS, render_frames


class BalloonTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(Path(balloon.__file__).with_suffix(".json").read_bytes())

    def test_cumulative_timing(self):
        frames = balloon.timeline(self.plan)
        self.assertEqual(len(frames), 12*FPS)
        self.assertEqual(frames[::3*FPS], [0, 1, 2, 3])
        for scene in self.plan["scenes"]:
            scene["planned_duration_ms"] = 1010
        self.assertEqual(len(balloon.timeline(self.plan)), 121)

    def test_unknown_action(self):
        self.plan["scenes"][1]["scene_spec"]["action"] = "unknown"
        with self.assertRaises(ValueError):
            balloon.timeline(self.plan)

    def test_template(self):
        def pixels(time):
            return balloon.draw(time, 270, 480).tobytes()
        self.assertEqual(pixels(1.42), pixels(1.42))
        self.assertEqual(len({pixels(n+.5) for n in range(4)}), 4)

    def test_pinned_plan(self):
        with tempfile.TemporaryDirectory() as root:
            files = AssetFiles(root)
            path = "assets/library/globo.json"
            target = Path(root)/path
            target.parent.mkdir(parents=True)
            target.write_text(json.dumps(self.plan))
            manager = Mock(files=files)
            manager.get.return_value = {"archived_at": None}
            manager.versions.return_value = [dict(vars(files.inspect(path)), version=2, status="ready")]
            manager.validate.return_value = {"valid": True}
            self.assertEqual(balloon.catalog_plan(manager, 7, 2), self.plan)
            manager.validate.assert_called_once_with(7, 2)
            with self.assertRaises(ValueError):
                balloon.catalog_plan(manager, 7, 1)
            target.write_text("{}")
            with self.assertRaises(ValueError):
                balloon.catalog_plan(manager, 7, 2)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            video = Path(root)/"existing.mp4"
            video.write_bytes(b"previous")
            with self.assertRaises(FileExistsError):
                render_frames(video, balloon.draw, 1)
            self.assertEqual(video.read_bytes(), b"previous")
