"""Check the local production dependencies and writable workspace."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def command_output(*args):
    return subprocess.run(
        args, check=True, capture_output=True, text=True, timeout=30
    ).stdout


def check_environment():
    root = Path(os.environ.get("WORKSPACE_ROOT", "/workspace"))
    versions = {}
    for name, option in (
        ("python3", "--version"), ("blender", "--version"),
        ("ffmpeg", "-version"), ("ffprobe", "-version")
    ):
        if shutil.which(name) is None:
            raise RuntimeError(f"Missing executable: {name}")
        versions[name] = command_output(name, option).splitlines()[0]

    filters = command_output("ffmpeg", "-hide_banner", "-filters")
    encoders = command_output("ffmpeg", "-hide_banner", "-encoders")
    if " ass " not in filters or " libx264 " not in encoders:
        raise RuntimeError("FFmpeg requires the ASS filter and libx264 encoder.")

    for name in ("assets", "episodes", "outputs"):
        folder = root / name
        if not folder.is_dir():
            raise RuntimeError(f"Missing workspace directory: {folder}")
        with tempfile.TemporaryFile(dir=folder):
            pass

    return {"status": "ready", "tools": versions}


if __name__ == "__main__":
    print(json.dumps(check_environment(), indent=2))
