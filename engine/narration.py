"""Explicitly opted-in generation of audio from approved episode scenes."""
import argparse
import asyncio
import json
import os
import re
import shutil
from uuid import uuid4
import wave

from engine.assets import AssetManager, AssetError, AssetFiles
from engine.voice_preview import SAMPLE_RATE, to_ms, timestamp, run
from engine.pocket_voice import LOCAL_PROFILES, PocketProvider

EDGE_PROFILE = "lorenzo-v1"
PROFILES = (EDGE_PROFILE,) + LOCAL_PROFILES


def apply_pronunciations(text, entries):
    """Entries arrive in specificity order. Replace once, without cascading."""
    mapping = {}
    for entry in entries:
        mapping.setdefault(entry["written_text"].casefold(), entry["spoken_text"])
    if not mapping:
        return text
    pattern = r"(?<!\w)(?:" + "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)) + r")(?!\w)"
    return re.sub(pattern, lambda match: mapping[match.group().casefold()], text, flags=re.IGNORECASE)


async def stream_edge(text, profile, mp3):
    import edge_tts
    words = []
    communicator = edge_tts.Communicate(text, profile["voice_key"], rate=profile["rate"],
                                        pitch=profile["pitch"], boundary="WordBoundary")
    with mp3.open("wb") as audio:
        async for chunk in communicator.stream():
            if chunk["type"] == "audio":
                audio.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"text": chunk["text"], "start_ms": round(chunk["offset"] / 10000),
                              "end_ms": round((chunk["offset"] + chunk["duration"]) / 10000)})
    if not words:
        raise ValueError("Provider did not return word timing")
    return words


def synthesize(text, profile, path):
    mp3 = path.with_suffix(".mp3")
    try:
        words = asyncio.run(asyncio.wait_for(stream_edge(text, profile, mp3), timeout=90))
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(mp3),
             "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(path)])
        return words
    finally:
        mp3.unlink(missing_ok=True)


def pcm_frames(path):
    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()) != (1, 2, SAMPLE_RATE, "NONE"):
            raise ValueError("Unexpected narration PCM format")
        frames = audio.getnframes()
        if not 0 < frames <= 60 * SAMPLE_RATE or len(audio.readframes(frames)) != frames * 2:
            raise ValueError("Invalid scene audio duration or data")
        return frames


def silence(path, duration_ms):
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        audio.writeframes(b"\0\0" * round(duration_ms * SAMPLE_RATE / 1000))


def normalize_words(words, duration):
    result = []
    last = 0
    for word in words:
        start, end = word["start_ms"], word["end_ms"]
        if not 0 <= start <= end <= duration + 100 or start < last:
            raise ValueError("Provider word timing outside the audio")
        start, end = min(start, duration), min(end, duration)
        result.append({"text": word["text"], "start_ms": start, "end_ms": end})
        last = start
    return result


def assemble(folder, scenes, root):
    cumulative = 0
    captions = []
    timeline = []
    with wave.open(str(folder / "narracion.wav"), "wb") as combined:
        combined.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        for scene in scenes:
            path = root / scene["storage_path"]
            frames = pcm_frames(path)
            with wave.open(str(path), "rb") as audio:
                combined.writeframes(audio.readframes(frames))
            start = to_ms(cumulative)
            cumulative += frames
            end = to_ms(cumulative)
            item = dict(scene, start_ms=start, end_ms=end, duration_ms=end - start,
                        target_3_to_5_seconds=3000 <= end-start <= 5000)
            item["spoken_word_timing"] = [
                dict(word, start_ms=start + word["start_ms"], end_ms=start + word["end_ms"])
                for word in scene["spoken_word_timing"]]
            timeline.append(item)
            if scene["subtitle_text"]:
                captions.append(f"{len(captions)+1}\n{timestamp(start)} --> {timestamp(end)}\n{scene['subtitle_text']}\n")
    (folder / "subtitulos.srt").write_text("\n".join(captions), encoding="utf-8")
    manifest = {"duration_ms": to_ms(cumulative), "caption_timing": "whole-scene measured PCM",
                "word_timing": ("unavailable; measured scene boundaries only"
                                if any(s.get("provider") == "pocket-tts" for s in timeline)
                                else "provider spoken tokens; not canonical subtitle alignment"),
                "scenes": timeline}
    (folder / "timing.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


class NarrationFiles(AssetFiles):
    # Only generated scene WAVs are accepted; the public asset catalog retains
    # its original assets/library/ allowlist.
    path_pattern = re.compile(r"outputs/narration/script-[1-9][0-9]*-[a-f0-9]{32}/escena-[0-9]{2,3}\.wav")
    path_label = "outputs/narration/ (generated scene WAVs only)"


def generate(manager, script_id, *, regenerate_position=None, profile_key=EDGE_PROFILE, provider=None):
    """Serialize per episode; preserve immutable scene versions and retry safely."""
    from psycopg.types.json import Jsonb
    if profile_key not in PROFILES:
        raise ValueError("Unknown voice profile")
    local = profile_key in LOCAL_PROFILES
    if provider is None:
        provider = PocketProvider(profile_key) if local else synthesize
    provider_settings = getattr(provider, "settings", {})
    if local and not provider_settings.get("voice_state_sha256"):
        raise ValueError("Missing local voice-state identity")
    root = manager.files.root
    files = NarrationFiles(root)
    output = root / "outputs" / "narration"
    if output.parent.is_symlink() or output.is_symlink() or not output.resolve().is_relative_to(root):
        raise ValueError("Unsafe output directory")
    output.mkdir(parents=True, exist_ok=True)
    folder = output / ("script-" + str(script_id) + "-" + uuid4().hex)
    folder.mkdir()
    try:
        with manager.connect() as conn:
            script = conn.execute("SELECT episode_id FROM production.scripts WHERE id=%s", (script_id,)).fetchone()
            if not script:
                raise ValueError("Script not found")
            episode = conn.execute("SELECT * FROM production.episodes WHERE id=%s FOR UPDATE",
                                   (script["episode_id"],)).fetchone()
            script = conn.execute("SELECT * FROM production.scripts WHERE id=%s", (script_id,)).fetchone()
            if script["status"] != "approved" or episode["status"] != "production":
                raise ValueError("Only approved scripts in production may be narrated")
            profile = conn.execute("SELECT * FROM production.voice_profiles WHERE profile_key=%s",
                                   (profile_key,)).fetchone()
            if not profile or profile["provider"] != ("pocket-tts" if local else "edge-tts"):
                raise ValueError("Voice profile not configured")
            entries = conn.execute("""
                SELECT written_text, spoken_text FROM production.pronunciation_dictionary
                WHERE status='verified' AND language_code=%s AND provider IN ('', %s)
                    AND voice_key IN ('', %s)
                ORDER BY (voice_key <> '') DESC, (provider <> '') DESC, id DESC
            """, (episode["language_code"], profile["provider"], profile["voice_key"])).fetchall()
            scenes = conn.execute("SELECT * FROM production.scenes WHERE script_id=%s ORDER BY position",
                                  (script_id,)).fetchall()
            if not scenes or (regenerate_position is not None and regenerate_position not in {s["position"] for s in scenes}):
                raise ValueError("No scene plan or invalid regeneration position")
            timeline = []
            for scene in scenes:
                text = apply_pronunciations(scene["spoken_text"], entries)
                settings = {"rate": profile["rate"], "pitch": profile["pitch"], "silent": not text,
                            "sample_rate": SAMPLE_RATE, "planned_duration_ms": scene["planned_duration_ms"],
                            **provider_settings}
                previous = conn.execute("""
                    SELECT v.*, f.storage_path, f.sha256 FROM production.voiceovers v
                    JOIN production.media_files f ON f.id=v.file_id
                    WHERE v.scene_id=%s ORDER BY v.version DESC LIMIT 1
                """, (scene["id"],)).fetchone()
                reuse = False
                if previous and scene["position"] != regenerate_position and previous["voice_profile_id"] == profile["id"] and previous["spoken_text"] == text:
                    old_settings = previous["settings"]
                    if all(old_settings.get(k) == v for k,v in settings.items()):
                        try:
                            info = files.inspect(previous["storage_path"])
                            reuse = info.sha256 == previous["sha256"]
                        except AssetError:
                            pass
                if reuse:
                    record = previous
                    path = root / record["storage_path"]
                    words = record["settings"]["spoken_word_timing"]
                else:
                    path = folder / f"escena-{scene['position']:02}.wav"
                    if text:
                        words = provider(text, profile, path)
                        if not words and not local:
                            raise ValueError("Missing spoken word timing")
                        if local and words:
                            raise ValueError("Unexpected PocketTTS word timing")
                    else:
                        silence(path, scene["planned_duration_ms"])
                        words = []
                    frames = pcm_frames(path)
                    words = normalize_words(words, to_ms(frames))
                    info = files.inspect(path.relative_to(root).as_posix())
                    media = conn.execute("""
                        INSERT INTO production.media_files(storage_path, sha256, size_bytes, media_type)
                        VALUES (%s,%s,%s,%s) RETURNING id
                    """, (info.storage_path, info.sha256, info.size_bytes, info.media_type)).fetchone()
                    record = conn.execute("""
                        INSERT INTO production.voiceovers(scene_id, version, file_id, provider, voice_key,
                            spoken_text, duration_ms, settings, voice_profile_id)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, version
                    """, (scene["id"], previous["version"]+1 if previous else 1, media["id"],
                          profile["provider"], profile["voice_key"], text, to_ms(frames),
                          Jsonb(dict(settings, spoken_word_timing=words)), profile["id"])).fetchone()
                timeline.append({"scene_id": scene["id"], "position": scene["position"], "voiceover_id": record["id"],
                                 "version": record["version"], "subtitle_text": scene["subtitle_text"],
                                 "spoken_text": text, "storage_path": path.relative_to(root).as_posix(),
                                 "spoken_word_timing": words, "reused": reuse,
                                 "provider": profile["provider"], "voice_profile": profile_key})
            assemble(folder, timeline, root)
        return folder
    except BaseException:
        # On an uncertain commit outcome preserve the files for reconciliation.
        # Normal pre-commit failures may safely remove them.
        if not (folder / "timing.json").exists():
            shutil.rmtree(folder, ignore_errors=True)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script-id", type=int, required=True)
    parser.add_argument("--regenerate-position", type=int)
    parser.add_argument("--voice-profile", choices=PROFILES, default=os.getenv("NARRATION_PROFILE", EDGE_PROFILE))
    parser.add_argument("--allow-online", action="store_true", help="Send the approved spoken text to the online provider")
    args = parser.parse_args(argv)
    if args.script_id < 1 or (args.regenerate_position is not None and args.regenerate_position < 1):
        parser.error("Positive identifiers are required")
    if args.voice_profile not in PROFILES:
        parser.error("Unknown voice profile")
    if args.voice_profile == EDGE_PROFILE and not args.allow_online:
        parser.error("Edge TTS requires explicit --allow-online")
    if args.voice_profile in LOCAL_PROFILES and args.allow_online:
        parser.error("PocketTTS is offline; omit --allow-online")
    try:
        folder = generate(AssetManager.from_environment(), args.script_id, regenerate_position=args.regenerate_position, profile_key=args.voice_profile)
    except Exception as exc:
        parser.exit(1, f"Narration failed ({type(exc).__name__}). Check script approval, database, audio and provider access.\n")
    print(f"Narration complete: {folder}", flush=True)


if __name__ == "__main__":
    main()
