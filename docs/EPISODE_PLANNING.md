# Episode planning contract

The versioned migration `0002_episode_planning.sql` and internal planning
API support persisted episode drafts, ordered shot plans and explicit review.
Automatic research, script generation and n8n workflows are future steps.

## Editorial journey

1. Create an episode idea and research sources.
2. Verify the sources, record the claims they support and create a draft
   revision of the script.
3. Plan ordered visual shots. Store canonical subtitles separately from
   spoken text so a narration engine may adapt pronunciation without changing
   spelling. Use actual audio timing in a later phase; 3–5 seconds is a
   target, not a hard limit.
4. Select a render mode per shot: `motion_2d`, `motion_2_5d` or
   `blender_3d`. Pin exact reusable asset versions through `scene_assets`.
5. Obtain human review of the complete script and scene plan. Record approval
   to advance the episode to production (not publication). Requests for changes
   close the draft and require a new script revision.

## New database fields

- `research_sources`: per-episode reference, publisher, notes and verification
  state. A verified source requires a verification timestamp; a database row
  does not establish the truth of its claims.
- `script_sources`: links script versions to sources and claim notes. Composite
  foreign keys enforce that both belong to the same episode.
- `script_reviews`: human review decisions and checklist evidence. The API enforces approval
  transitions and freezes closed revisions.
- `scenes.subtitle_text`: canonical displayed spelling, migrated from
  the original `narration` column. Existing rows are preserved.
- `scenes.spoken_text`: narrator input; initially copied from the canonical
  subtitle text for existing scenes.
- `scenes.render_mode`: chosen renderer per scene, defaulting to motion 2D.
- `pronunciation_dictionary`: language, canonical and spoken forms, optional
  provider/voice scope, and draft/verified/disabled state. Case-insensitive
  unique terms per scope. A draft candidate for clutch → cloch is seeded;
  only verified entries may be applied automatically by the future engine.

No generated script, episode, media or workflow is seeded.

## Database verification

```powershell
docker compose up -d --build
docker compose logs migrations
docker compose run --rm --no-deps --entrypoint psql migrations -X -v ON_ERROR_STOP=1 -f /migrations/tests/catalog_smoke.sql
docker compose run --rm --no-deps --entrypoint psql migrations -X -v ON_ERROR_STOP=1 -f /migrations/tests/episode_planning_smoke.sql
```

Both smoke tests roll back their synthetic records. The original migration
remains unchanged. This is an additive phase except for the explicit scene
column rename, so use the latest code when working with the planning schema.

## Internal HTTP API

Base URL inside n8n: `http://renderer:8000`. Send JSON request bodies with
`Content-Type: application/json`. The API is not exposed to the host or
authenticated independently: it is for trusted local Compose clients only.
A review records the supplied reviewer name, not a verified user identity.
Do not automatically approve via an AI node.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /episodes | Create idea (slug, title, optional premise) |
| GET | /episodes?limit=50&offset=0 | List episodes |
| GET | /episodes/{e} | Read episode |
| GET | /episodes/{e}/history | Status changes |
| GET / POST | /episodes/{e}/sources | List / register references |
| POST | /episodes/{e}/sources/{s}/review | Set status to verified or rejected |
| GET / POST | /episodes/{e}/scripts | List / create revisions |
| GET | /episodes/{e}/scripts/{r} | Revision, linked sources and reviews |
| GET / POST | /episodes/{e}/scripts/{r}/scenes | Read / save complete ordered plan |
| POST | /episodes/{e}/scripts/{r}/review | Explicit human decision |
| GET | /pronunciations?language=es-CO | List dictionary entries (all statuses) |
| POST | /pronunciations | Register draft pronunciation candidate |

New rows return 201; identical create retries return 200; conflicting
revisions return 409. Bad inputs return 400 and missing records 404.
List responses use an `items` array. Source links are supplied by the client;
the API does not fetch URLs or check the claims. Verified sources linked to
closed revisions are frozen. A script must include at least one verified
source from the same episode, with a note explaining the claim it supports.

Example script revision (IDs illustrative, not seeded):

```json
{
  "version": 1,
  "body": "El clutch permite transmitir o interrumpir el movimiento.",
  "sources": [{"source_id": 1, "claim_note": "Operating principle"}]
}
```

Example scene plan:

```json
{
  "scenes": [
    {
      "position": 1,
      "subtitle_text": "El clutch.",
      "spoken_text": "El cloch.",
      "visual_direction": "Show the clutch discs, then separate them.",
      "render_mode": "blender_3d",
      "planned_duration_ms": 4000,
      "scene_spec": {},
      "assets": [{"asset_version_id": 1, "instance_key": "clutch"}]
    }
  ]
}
```

Positions start at 1 and are consecutive. The API validates the envelope and
ready, non-archived asset version references. Silent shots use two empty text
fields. Scene and instance specs are JSON objects; renderer-specific action
schemas, file integrity at render time and animation semantics are deferred
to the rendering phases. The human reviewer must judge full script coverage,
visual coherence and whether shot durations are plausible.

Approve only after reviewing the script, all scenes and their references:

```json
{
  "reviewer": "Owner",
  "decision": "approved",
  "checklist": {
    "technical_accuracy": true,
    "source_quality": true,
    "editorial_style": true,
    "scene_coherence": true,
    "planned_asset_rights": true
  }
}
```

All five checks must pass. Use `changes_requested` with notes to close an
unacceptable revision, then create the next consecutive revision. Existing
script bodies and plans are immutable; no planning edits after render jobs
exist. The previous approved script remains in history when superseded.
Pronunciation candidates remain draft until the narration phase adds actual
voice verification. No TTS or video is generated by this API.

## API verification in Docker

```powershell
docker compose up -d --build
docker compose exec renderer python3 -m unittest discover -s tests -v
docker compose exec renderer python3 -m tests.integration_episode_planning
docker compose exec n8n node -e "fetch('http://renderer:8000/episodes').then(r=>r.json()).then(console.log)"
```

The integration test uses a unique synthetic episode, source, asset, script
revisions and pronunciation candidate, then removes only those test records
and files. Do not use real editorial content as a smoke-test fixture.
