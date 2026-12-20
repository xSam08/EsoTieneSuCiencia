"""Real HTTP/PostgreSQL acceptance test with isolated disposable records."""
import shutil
from uuid import uuid4

from engine.assets import AssetManager
from engine.planning import CHECKS
from tests.integration_asset_manager import call


def main():
    manager = AssetManager.from_environment()
    slug = "planning-smoke-" + uuid4().hex
    relative = "assets/library/" + slug
    folder = manager.files.root / relative
    folder.mkdir(parents=True)
    (folder / "v001.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>')
    try:
        episode = {"slug": slug, "title": "Synthetic planning test"}
        eid = call("/episodes", episode, 201)["id"]
        assert call("/episodes", episode)["id"] == eid
        call("/episodes", {**episode, "title": "Different"}, 409)
        root = f"/episodes/{eid}"
        source = {"title": "Synthetic reference", "source_url": "https://example.invalid/" + slug}
        sid = call(root + "/sources", source, 201)["id"]
        assert call(root + "/sources", source)["id"] == sid
        script = {"version": 1, "body": "El clutch. Esto es una prueba.",
                  "sources": [{"source_id": sid, "claim_note": "Synthetic test claim"}]}
        call(root + "/scripts", script, 409)
        call(root + f"/sources/{sid}/review", {"status": "verified"})
        first = call(root + "/scripts", script, 201)["id"]
        assert call(root + "/scripts", script)["id"] == first
        call(root + "/scripts", {**script, "body": "Changed"}, 409)
        review = {"reviewer": "Smoke test", "decision": "approved", "checklist": dict.fromkeys(CHECKS, True)}
        first_path = root + f"/scripts/{first}"
        call(first_path + "/review", review, 409)
        call(first_path + "/review", {**review, "decision": "changes_requested", "notes": "Synthetic revision"}, 201)
        second = call(root + "/scripts", {**script, "version": 2}, 201)["id"]
        path = root + f"/scripts/{second}"
        asset = call("/assets", {"slug": slug, "name": "Synthetic planning asset", "kind": "other",
                                 "storage_path": relative + "/v001.svg"}, 201)
        pin = asset["version"]["id"]
        shot = {"position": 1, "subtitle_text": "El clutch.", "spoken_text": "El cloch.",
                "visual_direction": "Show the synthetic graphic", "render_mode": "motion_2_5d",
                "planned_duration_ms": 4000, "assets": [{"asset_version_id": pin, "instance_key": "graphic"}]}
        shot2 = {"position": 2, "subtitle_text": "Esto es una prueba.", "spoken_text": "Esto es una prueba.",
                 "visual_direction": "Move to close-up", "render_mode": "motion_2d", "planned_duration_ms": 3500}
        call(path + "/scenes", {"scenes": [{**shot, "assets": [{"asset_version_id": 9223372036854775807,
                                                               "instance_key": "missing"}]}, shot2]}, 409)
        assert call(path + "/scenes")["items"] == []
        plan = {"scenes": [shot, shot2]}
        result = call(path + "/scenes", plan, 201)["items"]
        assert result[0]["spoken_text"] == "El cloch." and result[0]["subtitle_text"] == "El clutch."
        assert result[0]["assets"][0]["asset_version_id"] == pin
        assert call(path + "/scenes", plan)["items"] == result
        call(path + "/review", {**review, "checklist": {}}, 400)
        approved = call(path + "/review", review, 201)
        assert call(path + "/review", review)["id"] == approved["id"]
        assert call(root)["status"] == "production"
        assert call(path)["status"] == "approved"
        assert call(first_path)["status"] == "superseded"
        call(path + "/scenes", {"scenes": [{**shot, "planned_duration_ms": 5000}, shot2]}, 409)
        assert [r["new_status"] for r in call(root + "/history")["items"]] == [
            "idea", "research", "scripting", "planning", "production"]
        entries = call("/pronunciations")["items"]
        assert any(r["written_text"] == "clutch" and r["spoken_text"] == "cloch" for r in entries)
        candidate = {"written_text": slug, "spoken_text": "prueba"}
        pronunciation = call("/pronunciations", candidate, 201)
        assert pronunciation["status"] == "draft"
        assert call("/pronunciations", candidate)["id"] == pronunciation["id"]
    finally:
        # Only synthetic rows belonging to the unique test slug/path are removed.
        with manager.connect() as conn:
            for table, where in (
                ("scene_assets", "scene_id IN (SELECT sc.id FROM production.scenes sc JOIN production.scripts s ON s.id=sc.script_id JOIN production.episodes e ON e.id=s.episode_id WHERE e.slug=%s)"),
                ("scenes", "script_id IN (SELECT s.id FROM production.scripts s JOIN production.episodes e ON e.id=s.episode_id WHERE e.slug=%s)"),
                ("script_reviews", "script_id IN (SELECT s.id FROM production.scripts s JOIN production.episodes e ON e.id=s.episode_id WHERE e.slug=%s)"),
                ("script_sources", "episode_id IN (SELECT id FROM production.episodes WHERE slug=%s)"),
                ("scripts", "episode_id IN (SELECT id FROM production.episodes WHERE slug=%s)"),
                ("research_sources", "episode_id IN (SELECT id FROM production.episodes WHERE slug=%s)"),
                ("episode_status_history", "episode_id IN (SELECT id FROM production.episodes WHERE slug=%s)"),
                ("episodes", "slug=%s"),
                ("asset_version_files", "asset_version_id IN (SELECT v.id FROM production.asset_versions v JOIN production.assets a ON a.id=v.asset_id WHERE a.slug=%s)"),
                ("asset_versions", "asset_id IN (SELECT id FROM production.assets WHERE slug=%s)"),
                ("assets", "slug=%s"),
                ("pronunciation_dictionary", "written_text=%s"),
            ):
                conn.execute(f"DELETE FROM production.{table} WHERE {where}", (slug,))
            conn.execute("DELETE FROM production.media_files WHERE strpos(storage_path, %s)=1", (relative + "/",))
        shutil.rmtree(folder)
    print("Episode planning integration smoke test passed")


if __name__ == "__main__":
    main()
