# Production roadmap

The goal is a local, repeatable production platform for original Colombian
Spanish engineering, science and technology explainers under the brand
**Eso Tiene Su Ciencia**. See [editorial guide](EDITORIAL.md).

## Working agreement

- `main`: stable releases.
- `dev`: integration of validated milestones.
- Each phase has one feature branch created from the latest validated `dev`.
- Development commits are published directly through the connected GitHub
  account. Verify attribution to xSam08 after publishing.
- The owner only checks out/pulls the feature branch and runs the documented
  local verification steps. No ZIP exchanges or manual cherry-picks.
- When the owner confirms local acceptance, merge the feature branch into
  `dev` through a pull request. Promote a tested integrated release from
  `dev` to `main` separately. Never rewrite existing history.
- Preserve the existing Docker volumes and n8n account. Add schema changes
  through new versioned migrations, never edit applied migrations.
- Commit code, tests, documentation and workflow exports only. Keep secrets,
  local media and output artifacts out of Git.

## Foundation (completed)

Docker Compose, PostgreSQL 15, n8n, Python/Blender/FFmpeg renderer, versioned
production catalog, and migration smoke tests were validated on the owner's
Windows computer. The brand is defined; its original visual identity remains to be developed.

## Phase 1 — Asset manager (`feature/asset-manager`)

Register, search, retrieve, validate and archive reusable resources using the
existing catalog and project-relative physical paths. Support vector graphics,
images, 3D models, Blender data-block references, animation clips and audio.
Keep an immutable version reference per scene. Verify files, hashes and
dependencies; reject unsafe paths and avoid duplicate registration. Expose
an internal API for n8n and future workers.

Acceptance: register a synthetic asset, find it by tags, retry registration
without duplicate records, create a new version, detect a changed/missing file,
and verify older versions are still addressable. Test on Windows Docker.

## Phase 2 — Editorial and episode management (`feature/episode-planning`)

Create episode, script revision and scene contracts, research/source references,
review checkpoints, and a scene JSON schema with asset references and planned
visual actions. Define an editorial guide and pronunciation dictionary.
Keep spoken text separate from display subtitles; never derive the canonical
spelling from phonetic narration. Preserve original Colombian humor without
profanity or slurs. Validate technical claims and platform-sensitive content.

Acceptance: create a short approved test script, split it into coherent shots,
validate scene definitions and preserve revision history. No full episode yet.

## Phase 3 — Narration and timing (`feature/narration`)

Evaluate natural Colombian male voices, preferably local or low-cost where
practical. Generate audio with provider-aware pronunciation overrides, measured
durations and word/phrase timing; keep canonical captions. Store audio metadata
and reusable pronunciations. No commitment to a paid service without approval.

Acceptance: a short Colombian narration pronounces technical terms acceptably
(e.g. spoken "cloch", caption "clutch"), with measured audio and aligned captions.

## Phase 4 — Motion graphics (`feature/motion-graphics`)

Build an original 2D/2.5D visual language and a deterministic local renderer
for vector/graphic scenes, camera moves, layered objects, arrows, force/heat
indicators, callouts, and transitions. Finalize a distinctive palette,
typography, character and reusable environments. Reference general techniques,
not another creator's characters, assets or distinctive visual identity.

Acceptance: render a 10–15 second original visual proof in vertical 1080x1920
with multiple action-coherent shots and reusable assets.

## Phase 5 — 3D rendering (`feature/blender-engine`)

Build reusable Blender scene templates, object/collection loading, exploded
views, assembly, mechanical motion, and camera animation. Support the local
renderer with CPU baseline and optional verified GPU configuration. Select
2D/2.5D or 3D per shot rather than requiring every shot to be 3D.

Acceptance: render a short original mechanical mechanism and reuse its
cataloged asset in a second shot, with stable orientation and visual continuity.

## Phase 6 — Jobs and video assembly (`feature/video-pipeline`)

Add a durable render job API, retries, cancellation, logs and artifact
registration. Assemble timed shots, narration, original/licensed sound effects,
and canonical synchronized subtitles using FFmpeg. Validate output metadata
and safe framing for vertical video. Make scene duration follow the actual
narration, normally targeting 3–5 seconds per shot.

Acceptance: produce and inspect a short assembled vertical video at
1080x1920, with synchronized sound and captions, no missing assets, and safe
retry behavior. Target 30 fps.

## Phase 7 — n8n orchestration (`feature/n8n-production`)

Connect the local workflows to the internal API and PostgreSQL, introduce human
approval steps, persist job state, and support resumable execution. Export
workflows without credentials. Configure a dedicated MCP tunnel only with the
owner's explicit cooperation; do not modify other projects' tunnels.

Acceptance: generate the proof video from structured inputs through n8n,
resume after a simulated failure, and reproduce the run without duplicates.

## Phase 8 — Pilot and quality assurance (`feature/pilot`)

Produce the first full original educational episode (initial target 45–60
seconds). Verify each engineering statement, narration, shot coherence,
caption timing, asset rights, editorial style and audio mix. Review locally
before posting. Extract reusable components into the shared asset library.

Acceptance: owner approves the finished pilot and integrated system. Merge
validated work into dev, then release to main when stable.

## Phase 9 — Publication and scale (`feature/publication`)

Prepare platform-specific exports, metadata, accessibility and manual approval
for TikTok and YouTube Shorts. Automatic posting is not enabled by default;
verify current platform requirements and rights before publishing. Track
publication results without exposing credentials or leaking private content.

Acceptance: approved platform-ready export and reproducible production for a
second topic. Add automatic posting only if separately authorized.
