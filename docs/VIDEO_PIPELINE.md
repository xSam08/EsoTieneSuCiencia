# Video assembly and captions

Run from the repository root after rebuilding the renderer. Replace TAKE with the directory name of an existing narration under outputs/narration.

```sh
docker compose exec renderer python3 -m engine.pipeline --take /workspace/outputs/narration/TAKE --output /workspace/outputs/video/preview.mp4
```

The take must contain narracion.wav (48 kHz mono PCM16) and matching timing.json. The default Blender preview expects the three scenes of the clutch test. For other scripts pass --clips with one local video per scene in order, including pauses. Clip audio is discarded. Use a new output filename each time.

The renderer rounds cumulative boundaries to 30 fps and rounds the last frame up to preserve the narration. It checks the vertical 1080×1920 H.264/AAC result before publishing.

## Word highlights

Use --no-captions for a clean export. By default the renderer displays subtitle_text verbatim apart from whitespace. Valid spoken_word_timing entries must match the written words ignoring case and punctuation. Otherwise the entire scene caption stays visible without highlighting. Split untimed text that cannot fit two lines.

For PocketTTS, --marks accepts a local JSON file following engine/clutch_marks.json. Supply the SHA-256 of the entire WAV, the exact written caption per scene and one absolute [start_ms, end_ms) interval per whitespace-separated word. Use an empty array for silent scenes. Reviewed marks override provider timing. Explicit mismatches fail. The included manual estimates are picked automatically only for the matching preview WAV. Recheck marks after regeneration. No automatic speech alignment is performed.
