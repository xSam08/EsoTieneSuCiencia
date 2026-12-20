import json
import hashlib
import os
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine.assets import AssetFiles, AssetError
from engine.narration import NarrationFiles, apply_pronunciations, assemble, normalize_words, pcm_frames, silence
from engine.voice_preview import SAMPLE_RATE
from engine.pocket_voice import PocketProvider
from engine.narration import main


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

    def test_local_profile_identity_and_missing_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "samuel-energetico-v1.safetensors"
            with self.assertRaises(ValueError):
                PocketProvider("samuel-energetico-v1", tmp)
            path.write_bytes(b"synthetic state")
            first = PocketProvider("samuel-energetico-v1", tmp)
            self.assertEqual(first.settings["voice_state_sha256"], hashlib.sha256(b"synthetic state").hexdigest())
            self.assertEqual(first.settings["pocket_model"], "spanish_24l")
            self.assertIsNone(first.model)
            path.write_bytes(b"different synthetic state")
            second = PocketProvider("samuel-energetico-v1", tmp)
            self.assertNotEqual(first.settings["voice_state_sha256"], second.settings["voice_state_sha256"])
            with self.assertRaises(ValueError):
                PocketProvider("../outside", tmp)
            with patch.dict(os.environ, {"HF_HUB_OFFLINE": "0"}):
                with self.assertRaises(ValueError):
                    first._load()

    def test_local_assembly_without_fabricated_timing(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            silence(root / "scene.wav", 1000)
            scene = {"storage_path": "scene.wav", "subtitle_text": "La CPU.",
                     "provider": "pocket-tts", "spoken_word_timing": []}
            result = assemble(root, [scene], root)
            self.assertEqual(result["scenes"][0]["spoken_word_timing"], [])
            self.assertEqual(result["word_timing"], "unavailable; measured scene boundaries only")
            self.assertIn("00:00:01,000", (root / "subtitulos.srt").read_text())

    def test_online_opt_in_and_offline_refuse_online(self):
        with patch.dict(os.environ, {"NARRATION_PROFILE": "lorenzo-v1"}):
            with self.assertRaises(SystemExit):
                main(["--script-id", "7"])
            with self.assertRaises(SystemExit):
                main(["--script-id", "7", "--voice-profile", "samuel-energetico-v1", "--allow-online"])
