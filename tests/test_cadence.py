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
        data = json.loads((self.source/"Assets"/"timing.json").read_text())
        rows = data["scenes"]
        self.assertEqual([r["added_pause_ms"] for r in rows],[0,0,210,270,0])
        self.assertAlmostEqual(rows[2]["gain_db"],2.98,places=2)
        self.assertEqual(rows[3]["start_ms"],2750)
        self.assertEqual(data["duration_ms"],4220)

    def test_no_double_processing(self):
        target = self.root/"redo"
        original = (self.source/"Assets"/"narracion.wav").read_bytes()
        reuse(self.source,target)
        self.assertEqual((target/"Assets"/"narracion.wav").read_bytes(),original)
        with self.assertRaises(FileExistsError):
            reuse(self.source,self.source)
        self.assertEqual((self.source/"Assets"/"narracion.wav").read_bytes(),original)

    def test_active_edges(self):
        samples = soften(array("h",[9000]*4800),1)
        self.assertEqual((samples[0],samples[-1]),(0,0))
        self.assertEqual(samples[150],9000)

    def test_lead_before_every_line(self):
        data = json.loads((self.source/"Assets"/"timing.json").read_text())
        with wave.open(str(self.source/"Assets"/"narracion.wav")) as f:
            for row in data["scenes"]:
                self.assertEqual(row["lead_ms"],100)
                f.setpos(row["start_ms"]*MS)
                self.assertEqual(f.readframes(4800),bytes(9600))
                self.assertTrue(any(f.readframes(100)))

    def test_retake_old_job(self):
        from engine.video_job import ORIGINAL, SCRIPT
        manifest = self.source/"Assets"/"timing.json"
        data = json.loads(manifest.read_text())
        for row,text in zip(data["scenes"],ORIGINAL):
            row.update(subtitle_text=text,spoken_text=text)
        manifest.write_text(json.dumps(data))
        seen = []
        def speak(text, profile, path):
            self.assertTrue(profile["preview_tail"])
            seen.append(text)
            line(path,3000)
        target = self.root/"retaken"
        voice(target,speak,source=self.source,retake=[1,2,3,4])
        self.assertEqual(seen,list(SCRIPT[:4]))
        self.assertEqual((self.source/"Assets"/"shot-5.wav").read_bytes(),(target/"Assets"/"shot-5.wav").read_bytes())
        self.assertEqual([r["subtitle_text"] for r in json.loads((target/"Assets"/"timing.json").read_text())["scenes"]],list(SCRIPT))
        with self.assertRaises(ValueError):
            voice(self.root/"bad",speak,source=self.source,retake=[6])
