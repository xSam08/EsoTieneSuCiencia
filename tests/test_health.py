"""Smoke-test the internal HTTP boundary without external dependencies."""
import json
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from engine.server import create_server


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server({"status": "ready"}, "127.0.0.1", 0)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def test_health(self):
        with urlopen(self.url + "/health", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.load(response), {"status": "ready"})

    def test_unknown_route(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(self.url + "/render", timeout=5)
        self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
