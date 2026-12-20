"""Episode planning, versioned scripts, sources and explicit human review."""
from urllib.parse import urlsplit

from engine.assets import SLUG_PATTERN, conflict, invalid, keys, not_found, string

MODES = {"motion_2d", "motion_2_5d", "blender_3d"}
CHECKS = {"technical_accuracy", "source_quality", "editorial_style", "scene_coherence", "planned_asset_rights"}
PLANNING_STATES = {"idea", "research", "scripting", "planning", "production"}


def integer(value, field, maximum=9223372036854775807):
    if type(value) is not int or not 1 <= value <= maximum:
        raise invalid(f"Invalid {field}")
    return value


def object_value(value, field):
    if not isinstance(value, dict):
        raise invalid(f"{field} must be an object")
    return value


def array_value(value, field, maximum=100, required=False):
    if not isinstance(value, list) or len(value) > maximum or (required and not value):
        raise invalid(f"Invalid {field} list")
    return value


def parse_episode(payload):
    keys(payload, {"slug", "title", "premise", "language_code"}, {"slug", "title"})
    slug = string(payload["slug"], "slug", 100)
    if not SLUG_PATTERN.fullmatch(slug):
        raise invalid("slug must be lowercase kebab-case")
    language = string(payload.get("language_code", "es-CO"), "language_code", 35)
    if language != "es-CO":
        raise invalid("The current editorial language is es-CO")
    return (slug, string(payload["title"], "title"), string(payload.get("premise", ""), "premise", 2000, True), language)


def parse_source(payload):
    keys(payload, {"title", "source_url", "publisher", "notes"}, {"title", "source_url"})
    url = string(payload["source_url"], "source_url", 2000)
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or any(c.isspace() for c in url):
            raise ValueError()
    except ValueError as exc:
        raise invalid("source_url must be an HTTP(S) URL without credentials") from exc
    return (string(payload["title"], "title"), url, string(payload.get("publisher", ""), "publisher", 250, True),
            string(payload.get("notes", ""), "notes", 4000, True))


def parse_script(payload):
    keys(payload, {"version", "body", "sources"}, {"version", "body", "sources"})
    version = integer(payload["version"], "version", 2147483647)
    body = string(payload["body"], "body", 30000)
    sources = {}
    for item in array_value(payload["sources"], "sources", required=True):
        keys(item, {"source_id", "claim_note"}, {"source_id", "claim_note"})
        source = integer(item["source_id"], "source_id")
        if source in sources:
            raise invalid("Duplicate source reference")
        sources[source] = string(item["claim_note"], "claim_note", 4000)
    return version, body, sources


def parse_scenes(payload):
    keys(payload, {"scenes"}, {"scenes"})
    scenes = []
    for position, item in enumerate(array_value(payload["scenes"], "scenes", required=True), 1):
        keys(item, {"position", "subtitle_text", "spoken_text", "visual_direction", "render_mode",
                    "planned_duration_ms", "scene_spec", "assets"},
             {"position", "subtitle_text", "spoken_text", "visual_direction", "render_mode", "planned_duration_ms"})
        if integer(item["position"], "position", 100) != position:
            raise invalid("Scene positions must be consecutive, starting at 1")
        subtitle = string(item["subtitle_text"], "subtitle_text", 2000, True)
        spoken = string(item["spoken_text"], "spoken_text", 2000, True)
        if bool(subtitle) != bool(spoken):
            raise invalid("Both speech and subtitle text must be present, or both empty for a silent shot")
        mode = string(item["render_mode"], "render_mode")
        if mode not in MODES:
            raise invalid("Unsupported render mode")
        refs = []
        instances = set()
        for ref in array_value(item.get("assets", []), "assets"):
            keys(ref, {"asset_version_id", "instance_key", "instance_spec"}, {"asset_version_id", "instance_key"})
            instance = string(ref["instance_key"], "instance_key", 100)
            if instance in instances:
                raise invalid("Duplicate scene asset instance key")
            instances.add(instance)
            refs.append({"asset_version_id": integer(ref["asset_version_id"], "asset_version_id"),
                         "instance_key": instance, "instance_spec": object_value(ref.get("instance_spec", {}), "instance_spec")})
        scenes.append({"position": position, "subtitle_text": subtitle, "spoken_text": spoken,
                       "visual_direction": string(item["visual_direction"], "visual_direction", 4000),
                       "render_mode": mode, "planned_duration_ms": integer(item["planned_duration_ms"], "planned_duration_ms", 60000),
                       "scene_spec": object_value(item.get("scene_spec", {}), "scene_spec"),
                       "assets": sorted(refs, key=lambda r: r["instance_key"])})
    return scenes


def parse_review(payload):
    keys(payload, {"reviewer", "decision", "notes", "checklist"}, {"reviewer", "decision", "checklist"})
    reviewer = string(payload["reviewer"], "reviewer")
    decision = string(payload["decision"], "decision")
    if decision not in {"approved", "changes_requested"}:
        raise invalid("Unsupported review decision")
    checklist = object_value(payload["checklist"], "checklist")
    if set(checklist) != CHECKS or any(type(x) is not bool for x in checklist.values()):
        raise invalid("Review checklist requires all five boolean fields")
    notes = string(payload.get("notes", ""), "notes", 4000, True)
    if decision == "approved" and not all(checklist.values()):
        raise invalid("Approval requires every review check to pass")
    if decision == "changes_requested" and not notes:
        raise invalid("A request for changes requires notes")
    return reviewer, decision, notes, checklist


class EpisodeManager:
    def __init__(self, connect):
        self.connect = connect

    def ready(self):
        with self.connect() as conn:
            conn.execute("SELECT subtitle_text, spoken_text, render_mode FROM production.scenes LIMIT 0")
            conn.execute("SELECT id FROM production.pronunciation_dictionary LIMIT 0")

    def _episode(self, conn, episode_id, lock=False):
        row = conn.execute("SELECT * FROM production.episodes WHERE id = %s" +
                           (" FOR UPDATE" if lock else ""), (episode_id,)).fetchone()
        if row is None:
            raise not_found("Episode not found")
        return row

    def _editable(self, conn, episode_id):
        row = self._episode(conn, episode_id, True)
        if row["status"] not in PLANNING_STATES:
            raise conflict("Episode is outside the planning lifecycle")
        if conn.execute("""
            SELECT 1 FROM production.render_jobs j JOIN production.scripts s ON s.id = j.script_id
            WHERE s.episode_id = %s LIMIT 1
        """, (episode_id,)).fetchone():
            raise conflict("Render jobs already exist; planning is locked")
        return row

    def _state(self, conn, episode_id, status):
        # Avoid duplicate status-history rows on idempotent requests.
        conn.execute("UPDATE production.episodes SET status = %s WHERE id = %s AND status <> %s",
                     (status, episode_id, status))

    def create_episode(self, payload):
        values = parse_episode(payload)
        with self.connect() as conn:
            row = conn.execute("""
                INSERT INTO production.episodes (slug, title, premise, language_code)
                VALUES (%s,%s,%s,%s) ON CONFLICT (slug) DO NOTHING RETURNING *
            """, values).fetchone()
            if row:
                return True, row
            row = conn.execute("SELECT * FROM production.episodes WHERE slug = %s", (values[0],)).fetchone()
            if tuple(row[k] for k in ("slug", "title", "premise", "language_code")) != values:
                raise conflict("Episode slug already exists with different content")
            return False, row

    def list_episodes(self, limit, offset):
        with self.connect() as conn:
            return conn.execute("SELECT * FROM production.episodes ORDER BY id LIMIT %s OFFSET %s",
                                (limit, offset)).fetchall()

    def get_episode(self, episode_id):
        with self.connect() as conn:
            return self._episode(conn, episode_id)

    def history(self, episode_id):
        with self.connect() as conn:
            self._episode(conn, episode_id)
            return conn.execute("SELECT * FROM production.episode_status_history WHERE episode_id = %s ORDER BY id",
                                (episode_id,)).fetchall()

    def add_source(self, episode_id, payload):
        values = parse_source(payload)
        with self.connect() as conn:
            episode = self._editable(conn, episode_id)
            row = conn.execute("""
                INSERT INTO production.research_sources(episode_id, title, source_url, publisher, notes)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT (episode_id, source_url) DO NOTHING RETURNING *
            """, (episode_id, *values)).fetchone()
            if row:
                if episode["status"] == "idea":
                    self._state(conn, episode_id, "research")
                return True, row
            row = conn.execute("SELECT * FROM production.research_sources WHERE episode_id = %s AND source_url = %s",
                               (episode_id, values[1])).fetchone()
            if tuple(row[k] for k in ("title", "source_url", "publisher", "notes")) != values:
                raise conflict("Source already exists with different metadata")
            return False, row

    def sources(self, episode_id):
        with self.connect() as conn:
            self._episode(conn, episode_id)
            return conn.execute("SELECT * FROM production.research_sources WHERE episode_id = %s ORDER BY id",
                                (episode_id,)).fetchall()

    def review_source(self, episode_id, source_id, payload):
        keys(payload, {"status"}, {"status"})
        status = string(payload["status"], "status")
        if status not in {"verified", "rejected"}:
            raise invalid("Source review must be verified or rejected")
        with self.connect() as conn:
            self._editable(conn, episode_id)
            row = conn.execute("SELECT * FROM production.research_sources WHERE episode_id = %s AND id = %s",
                               (episode_id, source_id)).fetchone()
            if row is None:
                raise not_found("Source not found")
            if row["status"] == status:
                return row
            if conn.execute("""
                SELECT 1 FROM production.script_sources ss JOIN production.scripts s ON s.id = ss.script_id
                WHERE ss.source_id = %s AND s.status IN ('approved','superseded') LIMIT 1
            """, (source_id,)).fetchone():
                raise conflict("Source is linked to a closed script revision")
            return conn.execute("""
                UPDATE production.research_sources SET status = %s, checked_at = now()
                WHERE episode_id = %s AND id = %s RETURNING *
            """, (status, episode_id, source_id)).fetchone()

    def _script(self, conn, episode_id, script_id):
        row = conn.execute("SELECT * FROM production.scripts WHERE episode_id = %s AND id = %s",
                           (episode_id, script_id)).fetchone()
        if row is None:
            raise not_found("Script not found")
        return row

    def _script_sources(self, conn, script_id):
        return conn.execute("SELECT source_id, claim_note FROM production.script_sources WHERE script_id = %s ORDER BY source_id",
                            (script_id,)).fetchall()

    def add_script(self, episode_id, payload):
        version, body, sources = parse_script(payload)
        with self.connect() as conn:
            self._editable(conn, episode_id)
            row = conn.execute("SELECT * FROM production.scripts WHERE episode_id = %s AND version = %s",
                               (episode_id, version)).fetchone()
            if row:
                current = {r["source_id"]: r["claim_note"] for r in self._script_sources(conn, row["id"])}
                if row["body"] != body or current != sources:
                    raise conflict("Script version is immutable; use a new revision")
                return False, row
            latest = conn.execute("SELECT COALESCE(max(version),0) AS latest FROM production.scripts WHERE episode_id = %s",
                                  (episode_id,)).fetchone()["latest"]
            if version != latest + 1:
                raise conflict("Script version must be the next consecutive version")
            if conn.execute("SELECT 1 FROM production.scripts WHERE episode_id = %s AND status = 'draft' LIMIT 1",
                            (episode_id,)).fetchone():
                raise conflict("Review the current draft before creating another revision")
            for source_id in sources:
                if not conn.execute("SELECT 1 FROM production.research_sources WHERE id = %s AND episode_id = %s AND status = 'verified'",
                                    (source_id, episode_id)).fetchone():
                    raise conflict("Every linked source must be verified and belong to this episode")
            row = conn.execute("""
                INSERT INTO production.scripts(episode_id, version, body) VALUES (%s,%s,%s) RETURNING *
            """, (episode_id, version, body)).fetchone()
            for source_id, note in sorted(sources.items()):
                conn.execute("INSERT INTO production.script_sources(script_id, source_id, episode_id, claim_note) VALUES (%s,%s,%s,%s)",
                             (row["id"], source_id, episode_id, note))
            self._state(conn, episode_id, "scripting")
            return True, row

    def scripts(self, episode_id):
        with self.connect() as conn:
            self._episode(conn, episode_id)
            return conn.execute("SELECT * FROM production.scripts WHERE episode_id = %s ORDER BY version", (episode_id,)).fetchall()

    def get_script(self, episode_id, script_id):
        with self.connect() as conn:
            row = self._script(conn, episode_id, script_id)
            row["sources"] = self._script_sources(conn, script_id)
            row["reviews"] = conn.execute("SELECT * FROM production.script_reviews WHERE script_id = %s ORDER BY id",
                                         (script_id,)).fetchall()
            return row

    def _scenes(self, conn, script_id):
        rows = conn.execute("""
            SELECT id, position, subtitle_text, spoken_text, visual_direction, render_mode, planned_duration_ms, scene_spec
            FROM production.scenes WHERE script_id = %s ORDER BY position
        """, (script_id,)).fetchall()
        for row in rows:
            row["assets"] = sorted(conn.execute("""
                SELECT a.asset_version_id, a.instance_key, a.instance_spec FROM production.scene_assets a
                JOIN production.scenes s ON s.id = a.scene_id
                WHERE s.script_id = %s AND s.position = %s ORDER BY a.instance_key
            """, (script_id, row["position"])).fetchall(), key=lambda r: r["instance_key"])
        return rows

    def scenes(self, episode_id, script_id):
        with self.connect() as conn:
            self._script(conn, episode_id, script_id)
            return self._scenes(conn, script_id)

    def plan(self, episode_id, script_id, payload):
        from psycopg.types.json import Jsonb
        planned = parse_scenes(payload)
        with self.connect() as conn:
            self._editable(conn, episode_id)
            script = self._script(conn, episode_id, script_id)
            existing = self._scenes(conn, script_id)
            if existing:
                if [{k: v for k, v in row.items() if k != "id"} for row in existing] != planned:
                    raise conflict("Scene plan is immutable; request changes and create a new script revision")
                return False, existing
            if script["status"] != "draft":
                raise conflict("Only draft scripts can receive a new scene plan")
            for scene in planned:
                row = conn.execute("""
                    INSERT INTO production.scenes(script_id, position, subtitle_text, spoken_text,
                       visual_direction, render_mode, planned_duration_ms, scene_spec)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
                """, (script_id, scene["position"], scene["subtitle_text"], scene["spoken_text"],
                      scene["visual_direction"], scene["render_mode"], scene["planned_duration_ms"], Jsonb(scene["scene_spec"]))).fetchone()
                for asset in scene["assets"]:
                    if not conn.execute("""
                        SELECT 1 FROM production.asset_versions v JOIN production.assets a ON a.id = v.asset_id
                        WHERE v.id = %s AND v.status = 'ready' AND a.archived_at IS NULL
                        FOR SHARE OF v, a
                    """, (asset["asset_version_id"],)).fetchone():
                        raise conflict("Scene asset version must exist, be ready and not be archived")
                    conn.execute("""
                        INSERT INTO production.scene_assets(scene_id, asset_version_id, instance_key, instance_spec)
                        VALUES (%s,%s,%s,%s)
                    """, (row["id"], asset["asset_version_id"], asset["instance_key"], Jsonb(asset["instance_spec"])))
            self._state(conn, episode_id, "planning")
            return True, self._scenes(conn, script_id)

    def review(self, episode_id, script_id, payload):
        from psycopg.types.json import Jsonb
        values = parse_review(payload)
        with self.connect() as conn:
            self._editable(conn, episode_id)
            script = self._script(conn, episode_id, script_id)
            previous = conn.execute("SELECT * FROM production.script_reviews WHERE script_id = %s ORDER BY id DESC LIMIT 1",
                                    (script_id,)).fetchone()
            if previous and tuple(previous[k] for k in ("reviewer", "decision", "notes", "checklist")) == values:
                return False, previous
            if script["status"] != "draft":
                raise conflict("This script revision is already closed")
            if values[1] == "approved":
                if not self._scenes(conn, script_id):
                    raise conflict("A scene plan is required before approval")
                if not self._script_sources(conn, script_id) or conn.execute("""
                    SELECT 1 FROM production.script_sources ss JOIN production.research_sources rs ON rs.id = ss.source_id
                    WHERE ss.script_id = %s AND rs.status <> 'verified' LIMIT 1
                """, (script_id,)).fetchone():
                    raise conflict("Script sources must be verified before approval")
                conn.execute("UPDATE production.scripts SET status = 'superseded' WHERE episode_id = %s AND status = 'approved'",
                             (episode_id,))
                conn.execute("UPDATE production.scripts SET status = 'approved' WHERE id = %s", (script_id,))
                self._state(conn, episode_id, "production")
            else:
                conn.execute("UPDATE production.scripts SET status = 'superseded' WHERE id = %s", (script_id,))
                self._state(conn, episode_id, "scripting")
            row = conn.execute("""
                INSERT INTO production.script_reviews(script_id, reviewer, decision, notes, checklist)
                VALUES (%s,%s,%s,%s,%s) RETURNING *
            """, (script_id, *values[:3], Jsonb(values[3]))).fetchone()
            return True, row

    def pronunciations(self, language):
        language = string(language, "language", 35)
        with self.connect() as conn:
            return conn.execute("SELECT * FROM production.pronunciation_dictionary WHERE language_code = %s ORDER BY written_text, id",
                                (language,)).fetchall()

    def add_pronunciation(self, payload):
        keys(payload, {"language_code", "written_text", "spoken_text", "provider", "voice_key", "notes"},
             {"written_text", "spoken_text"})
        values = (string(payload.get("language_code", "es-CO"), "language_code", 35),
                  string(payload["written_text"], "written_text"), string(payload["spoken_text"], "spoken_text"),
                  string(payload.get("provider", ""), "provider", 100, True),
                  string(payload.get("voice_key", ""), "voice_key", 100, True),
                  string(payload.get("notes", ""), "notes", 2000, True))
        if values[4] and not values[3]:
            raise invalid("Voice-specific pronunciation needs a provider")
        with self.connect() as conn:
            row = conn.execute("""
                INSERT INTO production.pronunciation_dictionary(language_code, written_text, spoken_text,provider,voice_key,notes)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *
            """, values).fetchone()
            if row:
                return True, row
            row = conn.execute("""
                SELECT * FROM production.pronunciation_dictionary
                WHERE language_code = %s AND lower(written_text) = lower(%s) AND provider = %s AND voice_key = %s
            """, (values[0], values[1], values[3], values[4])).fetchone()
            if row["spoken_text"] != values[2] or row["notes"] != values[5]:
                raise conflict("Pronunciation already exists with different content")
            return False, row
