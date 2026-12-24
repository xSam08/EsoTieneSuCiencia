import unittest
from engine.alignment import intervals, vocabulary


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(subtitle_text="El clutch.", spoken_text="El cloch.",
                        start_ms=1000, end_ms=1560)
        self.words = [dict(word="el", start=.36, end=.51, conf=1),
                      dict(word="clutch", start=.51, end=.78, conf=.91)]

    def decode(self):
        return intervals(self.row, vocabulary(self.row), self.words)

    def test_alias_padding_offset_and_end_clamp(self):
        self.assertEqual(self.decode(), ((1160,1310),(1310,1560)))

    def test_missed_word(self):
        self.words.pop(0)
        self.assertEqual(self.decode(), ())

    def test_low_confidence(self):
        self.words[1]["conf"] = .5
        self.assertEqual(self.decode(), ())

    def test_overlap(self):
        self.words[1]["start"] = .48
        self.assertEqual(self.decode(), ())

    def test_unknown_and_silence(self):
        for phrase in ("", "El disco.", "El 2.", "El disco gira."):
            self.assertEqual(vocabulary(dict(subtitle_text=phrase, spoken_text="El cloch.")), [])
        self.words[0]["word"] = "[unk]"
        self.assertEqual(self.decode(), ())
