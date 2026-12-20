# Motion graphics — Phase 4 preview

## Full-screen gear proof v3

A single camera travels through a vertical scene with two parallax grids.
Turquoise drives amber. The schematic flanks sample involutes with clearance.
The camera follows the white point on one tooth during slow motion.

| Seconds | Action |
| --- | --- |
| 0–2 | Rotating input enters the frame |
| 2–4 | Pull back to reveal the output |
| 4–6 | Push into the mesh |
| 6–8 | Follow the marked tooth |
| 8–10 | Pull back through depth layers |
| 10–12 | Two clockwise turns drive one counterclockwise turn |

Both angular speeds share a ramp and maintain the 2:1 ratio. Black dots
show shaft rotation. Only the final comparison uses text and arrows.

## Local verification

From the repository root, after pulling the feature branch:

```powershell
docker compose up -d --build
docker compose exec renderer python3 -m unittest discover -s tests -v
docker compose exec renderer python3 -m engine.motion
explorer.exe .\outputs\motion
```

The first render writes `outputs/motion/engranajes-v3.mp4`. To render again
without replacing it, choose a new path:

```powershell
docker compose exec renderer python3 -m engine.motion --output /workspace/outputs/motion/engranajes-v3-take2.mp4
```

Or explicitly pass `--overwrite`. The output is staged and only moved into
place after FFmpeg has encoded all frames. H.264, yuv420p, 360 frames, 12 seconds.
Generated output stays out of Git. No database migrations, voice samples or
credentials are involved.

## Implementation boundaries

`engine.motion` uses Pillow to rasterize original vector-like shapes in a
fixed design coordinate space and FFmpeg to encode frames. Camera transforms,
gears, arrows, text and drawing layers are reusable Python primitives.
The proof timeline is fixed, not yet connected to the episode scene schema.
The voice narrations, canonical subtitles and catalog are not altered.
The annotations are separate from timed captions. No audio is included intentionally.

## Balloon study

Run `docker compose exec renderer python3 -m engine.balloon` for
`outputs/motion/globo-v1.mp4`. The silent study uses the same encoder.
The arrows compare buoyancy and weight qualitatively during initial lift.
The mountain layers move at different speeds as Chispa rises.

Edit a copy of engine/balloon.json and pass --plan PATH inside the container
to retime scenes. Keep the four actions in order, each 1000–60000 ms.
The template accepts silent procedural shots only. For a registered JSON
animation plan, pass --catalog ASSET_ID VERSION instead. The worker checks
the pinned ready version, dependencies and checksum before parsing.
The catalog path needs PostgreSQL. The default plan works offline.

Phase 5 introduces Blender templates. Phase 6 assembles narration and captions.
