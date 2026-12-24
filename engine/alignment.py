"""Offline Spanish word estimates from constrained Vosk recognition."""
import json
from pathlib import Path
import subprocess
import sys

from engine.captions import normalize

MODEL = Path("/opt/recognition/vosk-model-small-es-0.42")
PAD_MS = 200
RATE = 16000


def vocabulary(row):
    written = [normalize(w) for w in row["subtitle_text"].split()]
    spoken = [normalize(w) for w in row.get("spoken_text", "").split()]
    if not written or len(written) != len(spoken):
        return []
    # Vosk's Spanish lexicon includes clutch but not the phonetic spelling cloch.
    for i, (a, b) in enumerate(zip(written, spoken)):
        if not a.isalpha() or (a != b and (a, b) != ("clutch", "cloch")):
            return []
    return written


def intervals(row, expected, words):
    if not expected or [w["word"] for w in words] != expected:
        return ()
    base, limit = row["start_ms"], row["end_ms"]
    previous = base
    times = []
    for word in words:
        start = max(base, base + round(word["start"] * 1000) - PAD_MS)
        end = min(limit, base + round(word["end"] * 1000) - PAD_MS)
        if not (word.get("conf", 0) >= .75 and previous <= start < end):
            return ()
        times.append((start, end))
        previous = end
    return tuple(times)


def recognize(vosk, model, audio, row, expected):
    data = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-ss", str(row["start_ms"]/1000),
        "-t", str(row["duration_ms"]/1000), "-i", str(audio.resolve()),
        "-ar", str(RATE), "-ac", "1", "-f", "s16le", "-"
    ])
    grammar = json.dumps([" ".join(expected), "[unk]"], ensure_ascii=False)
    recognizer = vosk.KaldiRecognizer(model, RATE, grammar)
    recognizer.SetWords(True)
    padding = bytes(2 * RATE * PAD_MS // 1000)
    recognizer.AcceptWaveform(padding + data + padding)
    return json.loads(recognizer.FinalResult()).get("result", [])


def align(audio, manifest, model_dir=MODEL):
    if model_dir == MODEL and model_dir.is_dir():
        sys.path.append(str(MODEL.parent))
    import vosk
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(model_dir))
    result = []
    for row in manifest["scenes"]:
        expected = vocabulary(row)
        words = recognize(vosk, model, audio, row, expected) if expected else []
        times = intervals(row, expected, words)
        result.append(times)
        status = times or ("scene only" if row["subtitle_text"] else "silent")
        print(f"Scene {row['position']} (ms): {status}", flush=True)
    return result
