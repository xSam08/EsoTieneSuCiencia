# Phase 5 • Radial bearing

From the project root with the existing local volumes mounted, run

```powershell
docker compose up -d --build renderer
docker compose exec renderer python3 -m unittest discover -s tests
docker compose exec renderer python3 -m engine.bearing --check-catalog
docker compose exec renderer python3 -m engine.bearing
Invoke-Item .\outputs\blender\rodamiento-v1.mp4
```

The check creates assets/library/bearing-v1.blend when missing, registers
the Bearing collection and verifies its dependencies and digest twice.
Both attempts must resolve to the same version ID. Keep the registered file
in place. Use a new slug and filename for geometry changes.

The default render revalidates that asset and loads the collection twice.
The camera orbits an exploded view for three seconds. A closer second shot
keeps the same shaft, orientation and angular phase while the inner ring
turns against a stationary outer ring. This schematic separation illustrates
the parts, not a physical manufacturing sequence. The cage follows an ideal
rolling model without slip. Workbench uses software rendering and a metal
matcap. FFmpeg encodes 180 frames at 1080x1920, 30 fps without audio.

For a temporary model without PostgreSQL pass --standalone. To repeat the
encode use --output /workspace/outputs/blender/rodamiento-v2.mp4 or opt into
--overwrite. No changes to Docker volumes, voice profiles or migrations
are needed.
