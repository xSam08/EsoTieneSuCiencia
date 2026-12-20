import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from engine.voice_preview import (DEEP_PRESETS, LORENZO_PRESETS, LORENZO_VOICE, PRESETS, SHOTS, SAMPLE_RATE,
                                  VOICE, audition, main, synthesize_edge, timestamp)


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

    def test_deep_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = audition(tmp, synthesize=synthetic, presets=DEEP_PRESETS)
            comparison = json.loads((result / "comparacion.json").read_text())
            self.assertEqual(len(comparison), 4)
            self.assertEqual({x["rate"] for x in comparison.values()}, {"+12%"})
            self.assertEqual({(x["voice"], x["pitch"]) for x in comparison.values()},
                             {(voice, pitch) for voice in (VOICE, LORENZO_VOICE)
                              for pitch in ("-5Hz", "-9Hz")})
            for preset in DEEP_PRESETS:
                metadata = comparison[preset.name]
                self.assertEqual(metadata["voice"], preset.voice)
                self.assertEqual(metadata["pitch"], preset.pitch)
                self.assertEqual(metadata["scenes"][0]["subtitle_text"], SHOTS[0].subtitle)
                self.assertEqual(metadata["scenes"][0]["spoken_text"], SHOTS[0].spoken)

    def test_provider_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "scene.wav"
            output.with_suffix(".mp3").touch()
            with patch("engine.voice_preview.run") as mocked:
                synthesize_edge(SHOTS[0], DEEP_PRESETS[-1], output)
            command = mocked.call_args_list[0].args[0]
            self.assertEqual(command[command.index("--voice") + 1], LORENZO_VOICE)
            self.assertIn("--rate=+12%", command)
            self.assertIn("--pitch=-9Hz", command)
            self.assertIn(SHOTS[0].spoken, command)

    def test_cli_comparison(self):
        with patch("engine.voice_preview.audition", return_value=Path("fixture")) as mocked:
            main(["--allow-online", "--comparison", "graves"])
        self.assertEqual(mocked.call_args.kwargs["presets"], DEEP_PRESETS)

    def test_lorenzo_speed_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = audition(tmp, synthesize=synthetic, presets=LORENZO_PRESETS)
            comparison = json.loads((result / "comparacion.json").read_text())
            self.assertEqual(len(comparison), 2)
            self.assertEqual({x["rate"] for x in comparison.values()}, {"+12%", "+17%"})
            self.assertEqual({x["voice"] for x in comparison.values()}, {LORENZO_VOICE})
            self.assertEqual({x["pitch"] for x in comparison.values()}, {"-9Hz"})
        with patch("engine.voice_preview.audition", return_value=Path("fixture")) as mocked:
            main(["--allow-online", "--comparison", "lorenzo"])
        self.assertEqual(mocked.call_args.kwargs["presets"], LORENZO_PRESETS)

    def test_cleanup(self):
        def failure(*args):
            raise RuntimeError("synthetic failure")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                audition(tmp, synthesize=failure)
            self.assertEqual(list(Path(tmp).iterdir()), [])
