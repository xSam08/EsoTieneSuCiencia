import tempfile
import unittest
from pathlib import Path

from engine.narration import silence
from engine.pipeline import Shot, timeline, clips_to_frames, read_take


def manifest(*lengths):
    items = []
    start = 0
    for i, ms in enumerate(lengths, 1):
        items.append(dict(position=i, start_ms=start, end_ms=start+ms,
                          duration_ms=ms, subtitle_text="" if i==2 else "El clutch."))
        start += ms
    return dict(duration_ms=start, scenes=items)


class PipelineTests(unittest.TestCase):
    def test_energy_and_silence(self):
        shots = timeline(manifest(560, 3000, 720), 4280*48)
        self.assertEqual([s.count for s in shots], [17,90,22])
        self.assertEqual(shots[1], Shot(17,107,""))
        self.assertEqual(shots[0].caption,"El clutch.")

    def test_regenerated_take(self):
        shots = timeline(manifest(480,3000,720),4200*48)
        self.assertEqual([s.count for s in shots], [14,90,22])

    def test_no_drift(self):
        shots = timeline(manifest(*([351]*100)),35100*48)
        self.assertEqual(shots[-1].stop,1053)
        for i,s in enumerate(shots):
            self.assertLessEqual(abs(s.start-i*351*.03),.501)

    def test_invalid_timeline(self):
        for key,value in (("start_ms",1),("position",7),("duration_ms",0)):
            plan = manifest(1000,200)
            plan["scenes"][1][key] = value
            with self.assertRaises(ValueError):
                timeline(plan,57600)
        with self.assertRaises(ValueError):
            timeline(manifest(500),48000)

    def test_one_clip_per_shot(self):
        with self.assertRaises(ValueError):
            clips_to_frames(None,[Shot(0,30,"")],[])

    def test_incomplete_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp)/"narracion.wav"
            silence(wav,1000)
            wav.write_bytes(wav.read_bytes()[:-200])
            with self.assertRaisesRegex(ValueError,"Truncated"):
                read_take(Path(tmp))
