"""Opt-in narration auditions: no database writes or automatic publication."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4
import wave

SAMPLE_RATE = 48000
VOICE = "es-CO-GonzaloNeural"
LORENZO_VOICE = "es-CL-LorenzoNeural"


@dataclass(frozen=True)
class Shot:
    subtitle: str
    spoken: str


@dataclass(frozen=True)
class Preset:
    name: str
    rate: str
    pitch: str
    voice: str = VOICE


SHOTS = (
    Shot("¿Cómo funciona el clutch de una motocicleta?",
         "¿Cómo funciona el cloch de una motocicleta?"),
    Shot("¡Eso tiene su ciencia, parce!", "¡Eso tiene su ciencia, parce!"),
    Shot("Sin él, parar en un semáforo sería todo un problema.",
         "Sin él, parar en un semáforo sería todo un problema."),
    Shot("Y no queremos convertir la moto en una bicicleta de lujo.",
         "Y no queremos convertir la moto en una bicicleta de lujo."),
)
PRESETS = (
    Preset("01-natural", "+0%", "+0Hz"),
    Preset("02-dinamica", "+12%", "+0Hz"),
    Preset("03-grave-dinamica", "+12%", "-5Hz"),
)


# Compare voice and pitch independently, holding the text and speed fixed.
DEEP_PRESETS = (
    Preset("01-gonzalo-grave", "+12%", "-5Hz"),
    Preset("02-gonzalo-mas-grave", "+12%", "-9Hz"),
    Preset("03-lorenzo-grave", "+12%", "-5Hz", LORENZO_VOICE),
    Preset("04-lorenzo-mas-grave", "+12%", "-9Hz", LORENZO_VOICE),
)
LORENZO_PRESETS = (
    DEEP_PRESETS[-1],
    Preset("05-lorenzo-mas-grave-rapido", "+17%", "-9Hz", LORENZO_VOICE),
)
COMPARISONS = {"original": PRESETS, "graves": DEEP_PRESETS, "lorenzo": LORENZO_PRESETS}


def run(command, timeout=90):
    subprocess.run(command, check=True, timeout=timeout, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def synthesize_edge(shot, preset, output):
    """Use the online provider only from the explicitly opted-in CLI."""
    mp3 = output.with_suffix(".mp3")
    run(["edge-tts", "--voice", preset.voice, "--rate=" + preset.rate, "--pitch=" + preset.pitch,
         "--text", shot.spoken, "--write-media", str(mp3)])
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(mp3),
         "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(output)])
    mp3.unlink()


def timestamp(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def to_ms(frames):
    return round(frames * 1000 / SAMPLE_RATE)


def build_variant(folder, preset, shots, synthesize):
    folder.mkdir()
    cues = []
    timeline = []
    total_frames = 0
    audio_path = folder / "narracion.wav"
    with wave.open(str(audio_path), "wb") as combined:
        combined.setnchannels(1)
        combined.setsampwidth(2)
        combined.setframerate(SAMPLE_RATE)
        for index, shot in enumerate(shots, 1):
            path = folder / f"escena-{index:02}.wav"
            synthesize(shot, preset, path)
            with wave.open(str(path), "rb") as audio:
                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(),
                    audio.getcomptype()) != (1, 2, SAMPLE_RATE, "NONE"):
                    raise ValueError("Unexpected PCM audio format")
                frames = audio.getnframes()
                if not 0 < frames <= SAMPLE_RATE * 60:
                    raise ValueError("Invalid audition scene duration")
                data = audio.readframes(frames)
                if len(data) != frames * 2:
                    raise ValueError("Truncated PCM audio")
                combined.writeframes(data)
            start = to_ms(total_frames)
            total_frames += frames
            end = to_ms(total_frames)
            cues.append(f"{index}\n{timestamp(start)} --> {timestamp(end)}\n{shot.subtitle}\n")
            timeline.append({"position": index, "subtitle_text": shot.subtitle, "spoken_text": shot.spoken,
                             "start_ms": start, "end_ms": end, "duration_ms": end - start,
                             "file": path.name, "target_3_to_5_seconds": 3000 <= end-start <= 5000})
    (folder / "subtitulos.srt").write_text("\n".join(cues), encoding="utf-8")
    result = {"provider": "edge-tts", "voice": preset.voice, "rate": preset.rate, "pitch": preset.pitch,
              "duration_ms": to_ms(total_frames), "audio": audio_path.name,
              "caption_timing": "whole-shot audio boundaries", "scenes": timeline}
    (folder / "timing.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def audition(output_root, synthesize=synthesize_edge, presets=PRESETS, shots=SHOTS):
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    destination = root / ("prueba-" + uuid4().hex[:12])
    staging = root / ("." + destination.name + "-partial")
    staging.mkdir()
    try:
        results = {}
        for preset in presets:
            results[preset.name] = build_variant(staging / preset.name, preset, shots, synthesize)
        (staging / "comparacion.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staging.rename(destination)
    except BaseException:
        shutil.rmtree(staging)
        raise
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-online", action="store_true", help="Send only the built-in sample lines to Edge TTS")
    parser.add_argument("--comparison", choices=COMPARISONS, default="original",
                        help="Original, deep voice or Lorenzo speed comparison")
    args = parser.parse_args(argv)
    if not args.allow_online:
        parser.error("This audition requires the online provider; pass --allow-online to opt in.")
    root = Path(os.getenv("WORKSPACE_ROOT", "/workspace")) / "outputs" / "voice-preview"
    try:
        destination = audition(root, presets=COMPARISONS[args.comparison])
    except (subprocess.SubprocessError, OSError, ValueError, EOFError, wave.Error) as exc:
        # Avoid displaying subprocess arguments or provider response data.
        parser.exit(1, f"Voice audition failed ({type(exc).__name__}). Check internet access and provider availability.\n")
    print(f"Voice audition complete: {destination}", flush=True)


if __name__ == "__main__":
    main()
