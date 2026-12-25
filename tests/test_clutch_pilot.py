from pathlib import Path
import tempfile
import unittest
import wave

from engine.captions import paint
from engine.clutch_pilot import SCRIPT, effects
from engine.motion import Canvas
from engine.pipeline import read_take
from engine.video_job import voice, validate


class ClutchPilotTests(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(len(SCRIPT),30)
        validate(SCRIPT, "clutch")
        with self.assertRaises(ValueError):
            validate(SCRIPT[:-1], "clutch")
        for text in SCRIPT:
            paint(Canvas(1080,1920),text,(),0)

    def test_two_minutes(self):
        def fake(text,profile,path):
            self.assertNotIn("clutch",text)
            n = int(path.stem.split("-")[1])
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,48000,0,"NONE","not compressed"))
                f.writeframes((b'\x00\x10'*50+b'\x00\xf0'*50)*(1550+20*n))

        with tempfile.TemporaryDirectory() as d:
            job = Path(d)/"001"
            voice(job,fake,story="clutch")
            audio,shots = read_take(job)
            self.assertEqual(shots[-1].stop,3600)
            self.assertTrue(all(0 <= e.frame < 3600 for e in effects(shots)))
            with wave.open(str(audio)) as f:
                self.assertEqual(f.getnframes(),120*48000)
            for i in range(1,31):
                with wave.open(str(job/"Assets"/f"paced-{i}.wav")) as f:
                    self.assertEqual(f.readframes(4800),bytes(9600))
