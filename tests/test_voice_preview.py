import json
from pathlib import Path
import tempfile
import unittest
import wave

from engine.voice_preview import PRESETS, SHOTS, SAMPLE_RATE, audition, timestamp


def synthetic(shot, preset, path):
    # A silent synthetic PCM fixture, not a real synthesized voice.
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(SAMPLE_RATE)
        audio.writeframes(b"\0\0" * (SAMPLE_RATE * 4))


class VoicePreviewTests(unittest.TestCase):
    def test_timestamp(self):
        self.assertEqual(timestamp(3723456), "01:02:03,456")

    def test_audition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = audition(root, synthesize=synthetic)
            self.assertEqual(len(list(root.iterdir())), 1)
            for preset in PRESETS:
                folder = result / preset.name
                timing = json.loads((folder / "timing.json").read_text())
                self.assertEqual(timing["duration_ms"], 16000)
                self.assertEqual(timing["scenes"][0]["spoken_text"], SHOTS[0].spoken)
                self.assertEqual(timing["scenes"][0]["subtitle_text"], SHOTS[0].subtitle)
                captions = (folder / "subtitulos.srt").read_text(encoding="utf-8")
                self.assertIn("clutch", captions)
                self.assertNotIn("cloch", captions)
                self.assertIn("00:00:04,000 --> 00:00:08,000", captions)
                with wave.open(str(folder / "narracion.wav"), "rb") as audio:
                    self.assertEqual(audio.getnframes(), SAMPLE_RATE * 16)

    def test_cleanup(self):
        def failure(*args):
            raise RuntimeError("synthetic failure")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                audition(tmp, synthesize=failure)
            self.assertEqual(list(Path(tmp).iterdir()), [])
