# Episode planning contract

The phase begins with versioned database migration
`0002_episode_planning.sql`. The API, workflow and generation steps are
not yet implemented.

## Editorial journey

1. Create an episode idea and research sources.
2. Verify the sources, record the claims they support and create a draft
   revision of the script.
3. Obtain human review of accuracy, Colombian editorial voice, platform
   suitability and media rights. A revision requiring changes is not a
   publication approval; create a new revision for substantive rewrites.
4. Plan ordered visual shots. Store canonical subtitles separately from
   spoken text so a narration engine may adapt pronunciation without changing
   spelling. Use actual audio timing in a later phase; 3–5 seconds is a
   target, not a hard limit.
5. Select a render mode per shot: `motion_2d`, `motion_2_5d` or
   `blender_3d`. Pin exact reusable asset versions through `scene_assets`.
6. Record approval and advance production state through the future API.

## New database fields

- `research_sources`: per-episode reference, publisher, notes and verification
  state. A verified source requires a verification timestamp; a database row
  does not establish the truth of its claims.
- `script_sources`: links script versions to sources and claim notes. Composite
  foreign keys enforce that both belong to the same episode.
- `script_reviews`: human review decisions and checklist evidence. Approval
  transitions and freeze rules are a future API responsibility.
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
