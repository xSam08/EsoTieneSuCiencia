from pathlib import Path
import tempfile
import unittest
import wave

from engine.pipeline import Shot
from engine.sound import clutch_events, mix


class SoundTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "voice.wav"
        self.shots = [Shot(0,17,"El clutch."),Shot(17,107,""),Shot(107,129,"Prueba.")]
        with wave.open(str(self.src), "wb") as f:
            f.setparams((1,2,48000,0,"NONE","not compressed"))
            f.writeframes(bytes(4280*96))

    def test_events_follow_take(self):
        for first in (14,17):
            events = clutch_events([Shot(0,first,"Clutch"),Shot(first,first+90,""),
                                    Shot(first+90,first+112,"Prueba.")])
            self.assertEqual(events[-1].frame, first+90)
            self.assertEqual([e.frame-first for e in events if e.kind=="air"], [2,47])

    def test_repeatable_and_preserves_duration(self):
        original = self.src.read_bytes()
        a, b = [mix(self.src,self.root/name,self.shots) for name in ("a.wav","b.wav")]
        self.assertEqual(self.src.read_bytes(), original)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        with wave.open(str(a)) as f:
            self.assertEqual(f.getnframes(),4280*48)
            f.setpos(48000)
            self.assertTrue(any(f.readframes(48000)))

    def test_zero_gain(self):
        path = mix(self.src,self.root/"dry.wav",self.shots,0)
        self.assertEqual(path.read_bytes(), self.src.read_bytes())

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            clutch_events(self.shots[:2])
        for gain in (-1,2.1,float("nan")):
            with self.assertRaises(ValueError):
                mix(self.src,self.root/"bad.wav",self.shots,gain)
