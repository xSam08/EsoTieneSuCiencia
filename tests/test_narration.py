import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine.assets import AssetFiles, AssetError
from engine.narration import NarrationFiles, apply_pronunciations, assemble, normalize_words, pcm_frames, silence
from engine.voice_preview import SAMPLE_RATE


class NarrationTests(unittest.TestCase):
    def test_generated_scene_path_is_separate_from_asset_catalog(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            relative = "outputs/narration/script-7-" + "a" * 32 + "/escena-01.wav"
            path = root / relative
            path.parent.mkdir(parents=True)
            silence(path, 1000)
            generated = NarrationFiles(root)
            self.assertEqual(generated.inspect(relative).storage_path, relative)
            self.assertEqual(generated.inspect(relative).size_bytes, path.stat().st_size)
            with self.assertRaises(AssetError):
                AssetFiles(root).inspect(relative)
            for invalid_path in ("assets/library/file.wav", "outputs/narration/../file.wav",
                                 relative.replace("escena-01.wav", "timing.json")):
                with self.assertRaises(AssetError):
                    generated.inspect(invalid_path)
            path.unlink()
            with self.assertRaises(AssetError):
                generated.inspect(relative)

    def test_pronunciations(self):
        entries = [{"written_text": "clutch", "spoken_text": "cloch"},
                   {"written_text": "clutch", "spoken_text": "another"},
                   {"written_text": "cloch", "spoken_text": "not cascading"}]
        self.assertEqual(apply_pronunciations("El CLUTCH, reclutch.", entries), "El cloch, reclutch.")

    def test_word_timing(self):
        self.assertEqual(normalize_words([{"text": "hola", "start_ms": 10, "end_ms": 1020}], 1000),
                         [{"text": "hola", "start_ms": 10, "end_ms": 1000}])
        with self.assertRaises(ValueError):
            normalize_words([{"text": "hola", "start_ms": 10, "end_ms": 2000}], 1000)

    def test_assembly_canonical_and_silent(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            silence(root / "a.wav", 1500)
            silence(root / "b.wav", 2000)
            silence(root / "c.wav", 500)
            self.assertEqual(pcm_frames(root / "a.wav"), SAMPLE_RATE * 1.5)
            scenes = [
                {"storage_path": "a.wav", "subtitle_text": "El clutch.", "spoken_word_timing": [
                    {"text": "cloch", "start_ms": 300, "end_ms": 700}]},
                {"storage_path": "b.wav", "subtitle_text": "", "spoken_word_timing": []},
                {"storage_path": "c.wav", "subtitle_text": "Fin.", "spoken_word_timing": [
                    {"text": "Fin", "start_ms": 0, "end_ms": 300}]},
            ]
            result = assemble(root, scenes, root)
            self.assertEqual(result["duration_ms"], 4000)
            self.assertEqual(result["scenes"][2]["spoken_word_timing"][0]["start_ms"], 3500)
            self.assertEqual(pcm_frames(root / "narracion.wav"), SAMPLE_RATE * 4)
            srt = (root / "subtitulos.srt").read_text(encoding="utf-8")
            self.assertIn("El clutch.", srt)
            self.assertNotIn("cloch", srt)
            self.assertIn("00:00:03,500 --> 00:00:04,000", srt)
            self.assertEqual(json.loads((root / "timing.json").read_text()), result)
