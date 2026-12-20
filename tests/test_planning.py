"""Planning validation and HTTP route tests without a database."""
import copy
import unittest
from unittest.mock import Mock
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import json

from engine.assets import AssetError
from engine.planning import CHECKS, parse_episode, parse_source, parse_script, parse_scenes, parse_review
from engine.server import create_server


def shot():
    return {"position": 1, "subtitle_text": "El clutch.", "spoken_text": "El cloch.",
            "visual_direction": "Separate the discs.", "render_mode": "blender_3d",
            "planned_duration_ms": 4000}


class ValidationTests(unittest.TestCase):
    def test_episode(self):
        self.assertEqual(parse_episode({"slug": "clutch-101", "title": "El clutch"})[-1], "es-CO")
        for data in ({"slug": "../bad", "title": "X"}, {"slug": "x", "title": " "},
                     {"slug": "x", "title": "X", "language_code": "en-US"}):
            with self.assertRaises(AssetError):
                parse_episode(data)

    def test_sources(self):
        self.assertEqual(parse_source({"title": "Reference", "source_url": "https://example.invalid/a"})[1],
                         "https://example.invalid/a")
        for url in ("file:///a", "https://u:p@example.invalid", "https://", "https://a b"):
            with self.assertRaises(AssetError):
                parse_source({"title": "X", "source_url": url})

    def test_script(self):
        ref = {"source_id": 1, "claim_note": "Friction"}
        self.assertEqual(parse_script({"version": 1, "body": "X", "sources": [ref]})[2], {1: "Friction"})
        for refs in ([], [ref, ref], [{"source_id": True, "claim_note": "X"}]):
            with self.assertRaises(AssetError):
                parse_script({"version": 1, "body": "X", "sources": refs})

    def test_shots(self):
        value = shot()
        self.assertNotEqual(parse_scenes({"scenes": [value]})[0]["spoken_text"], value["subtitle_text"])
        for changes in ({"position": 2}, {"render_mode": "invalid"}, {"planned_duration_ms": True},
                        {"spoken_text": ""}, {"scene_spec": []},
                        {"assets": [{"instance_key": "x", "asset_version_id": 1}]*2}):
            with self.assertRaises(AssetError):
                parse_scenes({"scenes": [{**value, **changes}]})
        self.assertEqual(parse_scenes({"scenes": [{**value, "spoken_text": "", "subtitle_text": ""}]})[0]["spoken_text"], "")

    def test_review(self):
        payload = {"reviewer": "Owner", "decision": "approved", "checklist": dict.fromkeys(CHECKS, True)}
        self.assertEqual(parse_review(payload)[1], "approved")
        invalid = copy.deepcopy(payload)
        invalid["checklist"]["technical_accuracy"] = False
        with self.assertRaises(AssetError):
            parse_review(invalid)
        with self.assertRaises(AssetError):
            parse_review({**payload, "decision": "changes_requested"})
        with self.assertRaises(AssetError):
            parse_review({**payload, "checklist": {}})


class PlanningRoutes(unittest.TestCase):
    def setUp(self):
        self.planner = Mock()
        self.planner.create_episode.return_value = (True, {"id": 1})
        self.planner.list_episodes.return_value = []
        self.planner.plan.return_value = (False, [{"id": 3}])
        self.planner.review.return_value = (True, {"id": 4})
        self.planner.pronunciations.return_value = []
        server = create_server({"status": "ready"}, "127.0.0.1", 0, planner=self.planner)
        Thread(target=server.serve_forever, daemon=True).start()
        self.root = f"http://127.0.0.1:{server.server_port}"
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def call(self, path, body=None):
        req = Request(self.root + path, data=json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            return exc.code, json.load(exc)

    def test_routes(self):
        self.assertEqual(self.call("/health")[0], 200)
        self.planner.ready.assert_called_once()
        self.assertEqual(self.call("/episodes", {"slug": "example"})[0], 201)
        self.assertEqual(self.call("/episodes?limit=2&offset=1")[0], 200)
        self.planner.list_episodes.assert_called_once_with(2, 1)
        self.assertEqual(self.call("/episodes/1/scripts/2/scenes", {"scenes": []}), (200, {"items": [{"id": 3}]}))
        self.planner.plan.assert_called_once_with(1, 2, {"scenes": []})
        self.assertEqual(self.call("/episodes/1/scripts/2/review", {})[0], 201)
        self.assertEqual(self.call("/pronunciations")[0], 200)
        self.planner.pronunciations.assert_called_once_with("es-CO")

    def test_invalid_routes(self):
        for path in ("/episodes?limit=0", "/episodes?limit=1&limit=2", "/episodes?x=1",
                     "/episodes/1?x=1", "/episodes/9999999999999999999"):
            self.assertEqual(self.call(path)[0], 400)
        self.assertEqual(self.call("/episodes/1/scripts/2/review")[0], 405)
        self.assertEqual(self.call("/episodes/1/invalid")[0], 404)
