# Motion graphics — Phase 4 preview

This is an original visual-language proposal, not a finalized brand or a
complete episode. The first proof explains two external gears with a 2:1
tooth-count ratio in Colombian Spanish. Its three four-second shots show
tooth contact, opposite rotation and the speed ratio. The tooth shapes are
schematic, not mechanically exact involute profiles.

## Visual direction v1 (pending owner approval)

- Dark technical laboratory: midnight blue (#101D2B), pale white (#F6F1E6),
  turquoise (#5CE0D2) for input/motion and amber (#FFC25C) for output/emphasis.
- DejaVu Sans bold for headings and labels; simple geometry, subtle grid,
  layered depth, concise educational annotations.
- An original small laboratory-instrument mascot (working name Chispa).
  The name, character and palette remain subject to owner approval.
- Vertical 1080x1920, 30 fps. Main text and mechanisms are kept away from
  the outer edges; platform UI safe areas will be checked before publication.
- Motion follows the explanation: consistent gear rotation across cuts,
  contact annotation, directional arcs, and measured ratio.
- No external graphics, models, audio or downloads during rendering.

## Local verification

From the repository root, after pulling the feature branch:

```powershell
docker compose up -d --build
docker compose exec renderer python3 -m unittest discover -s tests -v
docker compose exec renderer python3 -m engine.motion
explorer.exe .\outputs\motion
```

The first render writes `outputs/motion/engranajes-v2.mp4`. To render again
without replacing it, choose a new path:

```powershell
docker compose exec renderer python3 -m engine.motion --output /workspace/outputs/motion/engranajes-v3.mp4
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
The progress bar and annotations are visual elements rather than timed SRT
captions. No audio is included intentionally.

## Review before proceeding

- Inspect legibility, contrast, animation smoothness, and clarity of the
  explanation on a phone-sized screen.
- Approve or revise the palette, typography, illustration style and mascot.
- Next: add a data-driven shot contract, reusable environments, explicit
  force/heat indicators, more varied camera moves and transitions, and an
  asset-catalog integration. Then validate a second distinct scientific topic.
- Phase 5 adds actual 3D Blender templates. Phase 6 assembles the real
  narration, synchronized captions and audio with these visual shots.

## Camera pass v2

The continuous camera track in engine.motion zooms from the full pair to
2.25x at the tooth contact, pans from the driver to the driven gear and
returns to the wide view. The close-ups intentionally crop gear rims inside
the viewport. Labels remain in screen space. Black witness marks track each
gear. The same gear module now determines both tooth depths.
