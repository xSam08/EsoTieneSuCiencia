import json
from math import dist, tau
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine.moto import chain, LOOP, drive, effects
from engine.narration import silence
from engine.pipeline import read_take
from engine.video_job import MOTO, voice, reuse


class MotoTests(unittest.TestCase):
    def test_motion(self):
        for i in range(1000):
            s = LOOP*i/1000
            self.assertAlmostEqual(dist(chain(s),chain(s+1)),1,places=4)
            self.assertLess(dist(chain(s),chain(s+LOOP)),1e-9)
        self.assertEqual(drive(3,1,tau,180,320).tobytes(),
                         drive(4,0,tau,180,320).tobytes())

    def test_moto_take(self):
        calls = []
        def speak(text, profile, path):
            calls.append(text)
            silence(path,3900)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"001"
            voice(folder,speak,story="moto")
            self.assertIn("cloch",calls[1])
            _,shots = read_take(folder)
            self.assertEqual([s.caption for s in shots],list(MOTO))
            self.assertEqual(shots[-1].stop,600)
            self.assertTrue(all(0<=e.frame<600 for e in effects(shots)))
            manifest = json.loads((folder/"timing.json").read_text(encoding="utf8"))
            self.assertTrue(all(row["lead_ms"]==100 for row in manifest["scenes"]))
            with self.assertRaises(ValueError):
                reuse(folder,Path(tmp)/"002")
            calls.clear()
            voice(Path(tmp)/"003",speak,story="moto",source=folder,retake=[3])
            self.assertEqual(calls,[MOTO[2]])
