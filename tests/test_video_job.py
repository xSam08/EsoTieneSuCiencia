import json
import tempfile
import unittest
from pathlib import Path
from engine.video_job import voice, render, SCRIPT
from engine.narration import silence
from engine.pipeline import read_take, Shot
from engine.ratio import contacts, phase, draw
from math import tau


class JobTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = Path(t.name)/"job"

    def test_voice_timeline(self):
        lengths = iter((4600,4000,3500,3600,4300))
        voice(self.folder,lambda text,profile,path: silence(path,next(lengths)))
        _,shots = read_take(self.folder)
        self.assertEqual([s.caption for s in shots],list(SCRIPT))
        self.assertEqual(shots[-1].stop,615)
        self.assertEqual(len(contacts(shots)),63)
        with self.assertRaises(FileExistsError):
            voice(self.folder)

    def test_failed_voice(self):
        def fail(*args):
            raise ValueError("invalid voice")
        with self.assertRaises(ValueError):
            voice(self.folder,fail)
        self.assertEqual(json.loads((self.folder/"Assets"/"job.json").read_text())["state"],"failed")

    def test_render_guards(self):
        self.folder.mkdir()
        with self.assertRaises(FileNotFoundError):
            render(self.folder)
        self.assertFalse((self.folder/"render.lock").exists())
        (self.folder/"video.mp4").touch()
        with self.assertRaises(FileExistsError):
            render(self.folder)

    def test_turns_and_cuts(self):
        for i in range(4):
            self.assertAlmostEqual(phase(i,1),phase(i+1,0))
        self.assertAlmostEqual(phase(4,1)-phase(4,0),2*tau)
        self.assertEqual(len({draw(i,.65,180,320).tobytes() for i in range(5)}),5)

    def test_completed_layout_and_legacy_reuse(self):
        from engine.video_job import reuse
        voice(self.folder,lambda text,profile,path: silence(path,200))
        assets = self.folder/"Assets"
        self.assertEqual(set(self.folder.iterdir()),{assets})
        for file in assets.iterdir():
            file.rename(self.folder/file.name)
        assets.rmdir()
        target = self.folder.parent/"002"
        reuse(self.folder,target)
        render(target,auto=False)
        self.assertEqual({p.name for p in target.iterdir()},{"Assets","video.mp4"})
        self.assertGreater((target/"video.mp4").stat().st_size,0)
        expected = {"job.json","timing.json","narracion.wav","subtitulos.srt"}
        expected.update(f"{kind}-{i}.wav" for kind in ("paced","shot") for i in range(1,6))
        self.assertEqual({p.name for p in (target/"Assets").iterdir()},expected)
        self.assertEqual(json.loads((target/"Assets"/"job.json").read_text())["state"],"complete")
        with self.assertRaises(FileExistsError):
            render(target,auto=False)
