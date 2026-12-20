"""Local PostgreSQL acceptance: approved synthetic episode, two runs and regeneration."""
import argparse
import json
from uuid import uuid4
import shutil

from engine.assets import AssetManager
from engine.narration import generate, silence
from engine.planning import EpisodeManager, CHECKS


def prepare(manager):
    planner = EpisodeManager(manager.connect)
    slug = "narration-smoke-" + uuid4().hex
    _, episode = planner.create_episode({"slug": slug, "title": "Synthetic narration smoke test (not for publication)"})
    eid = episode["id"]
    _, source = planner.add_source(eid, {"title": "Synthetic QA fixture", "source_url": "https://example.invalid/" + slug})
    planner.review_source(eid, source["id"], {"status": "verified"})
    _, script = planner.add_script(eid, {"version": 1, "body": "El clutch. Esto es una prueba.",
        "sources": [{"source_id": source["id"], "claim_note": "Synthetic fixture only; no factual claim"}]})
    sid = script["id"]
    scenes = [{"position": i, "subtitle_text": text, "spoken_text": text, "visual_direction": "Synthetic shot",
               "render_mode": "motion_2d", "planned_duration_ms": 3000}
              for i,text in enumerate(("El clutch.", "", "Esto es una prueba."), 1)]
    planner.plan(eid, sid, {"scenes": scenes})
    planner.review(eid, sid, {"reviewer": "Synthetic QA", "decision": "approved", "checklist": dict.fromkeys(CHECKS, True)})
    return eid, sid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-audition", action="store_true", help="Keep an approved synthetic fixture for local online TTS")
    args = parser.parse_args()
    manager = AssetManager.from_environment()
    eid, sid = prepare(manager)
    if args.prepare_audition:
        print(f"Synthetic audition script_id={sid} (episode_id={eid}); not for publication")
        return
    calls = []
    folders = []

    def fake(text, profile, path):
        assert profile["voice_key"] == "es-CL-LorenzoNeural" and profile["rate"] == "+17%" and profile["pitch"] == "-9Hz"
        calls.append(text)
        silence(path, 1000)
        return [{"text": text, "start_ms": 100, "end_ms": 800}]

    try:
        for position in (None, None, 1):
            folder = generate(manager, sid, regenerate_position=position, provider=fake)
            folders.append(folder)
            manifest = json.loads((folder / "timing.json").read_text())
            assert manifest["duration_ms"] == 5000
            assert "El clutch." in (folder / "subtitulos.srt").read_text()
            if position:
                assert [s["version"] for s in manifest["scenes"]] == [2, 1, 1]
        assert calls == ["El cloch.", "Esto es una prueba.", "El cloch."]
        # Switching voices invalidates reuse; the local provider returns no word timing.
        local_calls = []

        def fake_local(text, profile, path):
            assert profile["profile_key"] == "samuel-energetico-v1"
            assert profile["provider"] == "pocket-tts"
            local_calls.append(text)
            silence(path, 1000)
            return []

        fake_local.settings = {"voice_state_sha256": "a" * 64}
        for position, expected in ((None, [3, 2, 2]), (None, [3, 2, 2]), (1, [4, 2, 2])):
            folder = generate(manager, sid, regenerate_position=position,
                              profile_key="samuel-energetico-v1", provider=fake_local)
            folders.append(folder)
            manifest = json.loads((folder / "timing.json").read_text())
            assert [s["version"] for s in manifest["scenes"]] == expected
            assert all(s["spoken_word_timing"] == [] for s in manifest["scenes"])
            assert manifest["word_timing"] == "unavailable; measured scene boundaries only"
            assert manifest["duration_ms"] == 5000
        assert local_calls == ["El clutch.", "Esto es una prueba.", "El clutch."]
        fake_local.settings = {"voice_state_sha256": "b" * 64}
        folder = generate(manager, sid, profile_key="samuel-energetico-v1", provider=fake_local)
        folders.append(folder)
        manifest = json.loads((folder / "timing.json").read_text())
        assert [s["version"] for s in manifest["scenes"]] == [5, 3, 3]
        assert local_calls[-2:] == ["El clutch.", "Esto es una prueba."]
        print("Narration PostgreSQL integration smoke test passed (Edge and local timing/reuse)")
    finally:
        with manager.connect() as conn:
            media = conn.execute("""
                SELECT file_id FROM production.voiceovers WHERE scene_id IN
                    (SELECT id FROM production.scenes WHERE script_id=%s)
            """, (sid,)).fetchall()
            conn.execute("DELETE FROM production.voiceovers WHERE scene_id IN (SELECT id FROM production.scenes WHERE script_id=%s)", (sid,))
            for row in media:
                conn.execute("DELETE FROM production.media_files WHERE id=%s", (row["file_id"],))
            for table in ("scenes", "script_reviews", "script_sources"):
                conn.execute(f"DELETE FROM production.{table} WHERE script_id=%s", (sid,))
            conn.execute("DELETE FROM production.scripts WHERE id=%s", (sid,))
            for table in ("research_sources", "episode_status_history"):
                conn.execute(f"DELETE FROM production.{table} WHERE episode_id=%s", (eid,))
            conn.execute("DELETE FROM production.episodes WHERE id=%s", (eid,))
        for folder in folders:
            shutil.rmtree(folder)


if __name__ == "__main__":
    main()
