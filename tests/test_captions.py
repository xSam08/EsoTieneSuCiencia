import hashlib
import tempfile
import unittest
from pathlib import Path

from engine.captions import cues, paint
from engine.motion import Canvas


class CaptionTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(start_ms=100,end_ms=600,subtitle_text="El clutch.",
                        spoken_word_timing=[dict(text="El",start_ms=100,end_ms=200),
                                            dict(text="clutch",start_ms=220,end_ms=590)])
        self.manifest = {"scenes":[self.row]}

    def test_provider_punctuation(self):
        self.assertEqual(cues(None,self.manifest), [((100,200),(220,590))])

    def test_no_guesses(self):
        self.row["spoken_word_timing"][1]["text"] = "cloch"
        self.assertEqual(cues(None,self.manifest),[()])
        self.row["spoken_word_timing"] = []
        self.assertEqual(cues(None,self.manifest),[()])

    def test_review_is_pinned(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"take.wav"
            path.write_bytes(b"sample")
            marked = dict(caption="El clutch.", intervals=[[120,240],[250,590]])
            review = dict(audio_sha256=hashlib.sha256(b"sample").hexdigest(),scenes=[marked])
            self.assertEqual(cues(path,self.manifest,review),[((120,240),(250,590))])
            marked["intervals"][0][1] = 260
            with self.assertRaises(ValueError):
                cues(path,self.manifest,review)
            path.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError,"different take"):
                cues(path,self.manifest,review)

    def test_motion_and_silence(self):
        def pixels(frame,label="El clutch."):
            c = Canvas(270,480)
            paint(c,label,((100,200),(220,590)),frame)
            return c.image.tobytes()
        self.assertNotEqual(pixels(4),pixels(8))
        self.assertEqual(pixels(4,""),Canvas(270,480).image.tobytes())
