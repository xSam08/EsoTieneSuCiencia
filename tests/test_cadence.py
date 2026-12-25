from array import array
import json
from pathlib import Path
import tempfile
import unittest
import wave

from engine.cadence import MS, soften
from engine.video_job import voice, reuse


def line(path, volume, tail=0):
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,48000,0,"NONE","not compressed"))
        f.writeframes(array("h",[volume,-volume]*(MS*250)+[0]*(MS*tail)).tobytes())


class CadenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/"source"
        specs = iter([(4000,360),(4000,320),(2000,60),(4000,0),(4000,0)])
        voice(self.source,lambda t,p,path:line(path,*next(specs)))

    def test_existing_quiet_and_short_tails(self):
        data = json.loads((self.source/"timing.json").read_text())
        rows = data["scenes"]
        self.assertEqual([r["added_pause_ms"] for r in rows],[0,0,210,270,0])
        self.assertAlmostEqual(rows[2]["gain_db"],2.98,places=2)
        self.assertEqual(rows[3]["start_ms"],2450)
        self.assertEqual(data["duration_ms"],3720)

    def test_no_double_processing(self):
        target = self.root/"redo"
        original = (self.source/"narracion.wav").read_bytes()
        reuse(self.source,target)
        self.assertEqual((target/"narracion.wav").read_bytes(),original)
        with self.assertRaises(FileExistsError):
            reuse(self.source,self.source)
        self.assertEqual((self.source/"narracion.wav").read_bytes(),original)

    def test_active_edges(self):
        samples = soften(array("h",[9000]*4800),1)
        self.assertEqual((samples[0],samples[-1]),(0,0))
        self.assertEqual(samples[150],9000)
