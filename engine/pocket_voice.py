"""Offline PocketTTS 2.1.0 adapter for the owner's versioned voice states."""
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from engine.voice_preview import SAMPLE_RATE, run

MODEL = "spanish_24l"
VERSION = "2.1.0"
MODEL_REVISION = "39592ff23c9ef80098bb74895d104c26275fe2c9"
TOKENIZER_REVISION = "d29db7978e464fb90cb3359ee0c69a273b9142cc"
LOCAL_PROFILES = ("samuel-energetico-v1", "samuel-conversacional-v1")


class PocketProvider:
    """Lazy-load the model once per job; never use a network or another voice."""

    def __init__(self, profile_key, profiles_dir=None):
        if profile_key not in LOCAL_PROFILES:
            raise ValueError("Unknown local voice profile")
        directory = Path(profiles_dir or os.getenv("POCKET_PROFILES_DIR", "/voices"))
        source = directory / (profile_key + ".safetensors")
        if source.is_symlink() or not source.is_file():
            raise ValueError("Private voice profile is missing or unsafe")
        if not 0 < source.stat().st_size <= 128 * 1024 * 1024:
            raise ValueError("Invalid voice profile size")
        with source.open("rb") as handle:
            self._state_bytes = handle.read(128 * 1024 * 1024 + 1)
        if not 0 < len(self._state_bytes) <= 128 * 1024 * 1024:
            raise ValueError("Invalid voice profile size")
        self.settings = {
            "pocket_model": MODEL, "pocket_version": VERSION,
            "model_revision": MODEL_REVISION, "tokenizer_revision": TOKENIZER_REVISION,
            "voice_state_sha256": hashlib.sha256(self._state_bytes).hexdigest(),
            "quantized": False, "source_sample_rate": 24000,
        }
        self.model = self.state = None
        self.profile_key = profile_key

    def _load(self):
        if os.environ.get("HF_HUB_OFFLINE") != "1":
            raise ValueError("PocketTTS requires offline mode")
        from importlib.metadata import version
        from importlib.resources import files
        from pocket_tts import TTSModel
        if version("pocket-tts") != VERSION:
            raise ValueError("Unexpected PocketTTS version")
        config = files("pocket_tts").joinpath("config", MODEL + ".yaml").read_text()
        if MODEL_REVISION not in config or TOKENIZER_REVISION not in config:
            raise ValueError("Unexpected PocketTTS model configuration")
        model = TTSModel.load_model(language=MODEL, quantize=False)
        if not model.has_voice_cloning or model.sample_rate != 24000:
            raise ValueError("Cloning-enabled model or sample rate unavailable")
        with TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "voice.safetensors"
            snapshot.write_bytes(self._state_bytes)
            self.state = model.get_state_for_audio_prompt(str(snapshot))
        self.model = model

    def __call__(self, text, profile, path):
        if profile["profile_key"] != self.profile_key or profile["provider"] != "pocket-tts":
            raise ValueError("Unexpected local voice profile")
        if profile["rate"] != "+0%" or profile["pitch"] != "+0Hz":
            raise ValueError("Local voice is approved without pitch or rate effects")
        if self.model is None:
            self._load()
        import numpy as np
        from scipy.io.wavfile import write
        options = {"copy_state": True}
        if profile.get("preview_tail"):
            options["frames_after_eos"] = 5
        audio = self.model.generate_audio(self.state, text, **options).detach().cpu().numpy()
        audio = np.asarray(audio).reshape(-1)
        if not 0 < audio.size <= 60 * 24000 or not np.isfinite(audio).all() or not np.any(audio):
            raise ValueError("Invalid local synthesized audio")
        with TemporaryDirectory() as tmp:
            raw = Path(tmp) / "source.wav"
            write(str(raw), 24000, audio.astype("float32"))
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                 "-i", str(raw), "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(path)])
        # PocketTTS does not provide word boundaries.
        return []
