# Video assembly and captions

Run from the repository root after rebuilding the renderer. Replace TAKE with the directory name of an existing narration under outputs/narration.

```sh
docker compose exec renderer python3 -m engine.pipeline --take /workspace/outputs/narration/TAKE --output /workspace/outputs/video/preview.mp4
```

The take must contain narracion.wav (48 kHz mono PCM16) and matching timing.json. The default Blender preview expects the three scenes of the clutch test. For other scripts pass --clips with one local video per scene in order, including pauses. Clip audio is discarded. Use a new output filename each time.

The renderer rounds cumulative boundaries to 30 fps and rounds the last frame up to preserve the narration. It checks the vertical 1080×1920 H.264/AAC result before publishing.

## Word highlights

Use --no-captions for a clean export. By default the renderer displays subtitle_text verbatim apart from whitespace. Valid spoken_word_timing entries must match the written words ignoring case and punctuation. Otherwise the entire scene caption stays visible without highlighting. Split untimed text that cannot fit two lines.

For PocketTTS, --marks accepts a local JSON file following engine/clutch_marks.json. Supply the SHA-256 of the entire WAV, the exact written caption per scene and one absolute [start_ms, end_ms) interval per whitespace-separated word. Use an empty array for silent scenes. Reviewed marks override provider timing. Explicit mismatches fail. The included manual estimates are picked automatically only for the matching preview WAV. Recheck marks after regeneration. This default mode does not perform speech recognition.

## Automatic Spanish highlights

Append `--auto-align` to the pipeline command to ignore saved marks and estimate word intervals from the WAV. This mode is mutually exclusive with --marks and --no-captions. Docker downloads Vosk 0.3.45 and the checksum-pinned Spanish model vosk-model-small-es-0.42 during build. Recognition runs locally on CPU.

Each nonempty scene is decoded separately with a script-constrained vocabulary. The renderer prints absolute millisecond intervals, "silent" or "scene only". Highlights require a complete ordered match, confidence >= 0.75 for every token and non-overlapping intervals. This is an estimate, not independent verification of what was said. Spelling differences except clutch/cloch, numbers and missing words fall back to whole-scene text. Keep unmarked captions within two lines or provide reviewed marks.

## Clutch Foley (6.3)

Add `--clutch-sfx` to the Blender preview command to synthesize contact sounds and air sweeps locally. The optional linear gain ranges from 0 (dry) to 2. For example, `--clutch-sfx 0.7` lowers the effects without adjusting narration. Omitting the flag preserves the dry export. Use a new output filename.

The middle shot drives separation, return and reassembly. Effects are attenuated during the outer voice shots. The temporary mono PCM16 mix preserves the WAV sample count. External clips have no clutch event timeline and cannot use this preset.

## Offline multi-shot job (6.4)

After rebuilding the renderer, run from the migrated Windows checkout with the local compose.override.yaml present:

    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\gear-preview.ps1

The script uses the already provisioned local voice and model cache. It runs an isolated preview outside the approved database scripts. The voice stage synthesizes five Spanish lines. The renderer times five camera shots and gear contact sounds to the actual WAV and applies automatic captions. Frame images go directly to FFmpeg. The target is about 20 seconds. No time stretching is applied.

Each invocation creates outputs/video/NNN with job.json, scene WAVs, narration, timing, SRT and the final video.mp4. States are narrating, ready, rendering, complete or failed. After a handled render failure, pass -Resume ID to reuse the voice. A completed video cannot be overwritten. A hard crash can leave render.lock in place. Check for active renders before removing a stale empty lock directory. This CLI runs one local job, without an HTTP worker or n8n scheduler.

### Speech pacing

Gear previews retain the original shot-N.wav files. Before rendering, the mixer matches RMS levels within a limited range and tapers the edges of each line. It estimates quiet leading and trailing audio in 10 ms windows and adds only missing time toward 360 ms after a question or exclamation and 270 ms otherwise. It never cuts spoken content. These estimates can include low-level speech. Check gain_db and added_pause_ms in timing.json.

Use gear-preview.ps1 -Reuse SOURCE_ID for a fresh render from the five original WAV files without generating new speech. The renderer recalculates captions, animation and sound timing. The source job is left intact. The timing changes cannot repair missing syllables or change synthesized intonation.

Each gear shot now starts with 100 ms of voice silence (4800 PCM samples), including the opening shot. This is separate from the adaptive tail on the preceding line. New gear speech requests five PocketTTS frames after EOS. For example, use `-Reuse SOURCE_ID -Retake "1,2,3,4"` to synthesize only the revised first four lines and copy the original fifth WAV unchanged. Reuse without retakes keeps the original wording. Both paths rebuild timing from the dry files once in a fresh folder.

### Numbered video folders

The PowerShell launcher reserves 001, 002, 003 and so on in launch order using outputs/video/.video-sequence and existing numeric names. Failed starts can leave gaps. Resume uses the same folder. Reuse and retakes reserve new numbers. Use -Reuse 003 or -Resume 003. Old gear IDs are also accepted.

To optionally rename completed legacy jobs, close open videos and run gear-preview.ps1 -NumberExisting "ID1,ID2,ID3" with the original IDs in oldest-first order. It validates the batch first and moves each directory without overwriting existing numbers. The .legacy-job marker preserves the mapping for old commands. Repeating the same list is safe. This operation does not render or rebuild containers.

### Motorcycle preview

Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\moto-preview.ps1` after rebuilding the renderer. This uses the same local Samuel profile, offline model cache and numbered output sequence as gear-preview. No prior take or database seed is required. Use `-Resume 001` after a failed render or `-Reuse 001 -Retake "2,4"` to regenerate two voice lines in a new folder. Substitute the actual job number. Only reuse takes from the same story.

The five shots follow the rear wheel, the clutch engaging in Blender, a schematic gear pair, the chain and the launch. The model illustrates power flow with exaggerated plate clearance and illustrative speeds. Each shot follows the measured narration including 100 ms of lead silence. The spoken spelling is cloch and the caption is clutch. Blender frames are temporary inside the renderer.

Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\moto-preview.ps1 -Reuse 001` to compare the new visuals against the first motorcycle take. This keeps the original dry narration and writes to the next available folder.

The camera follows the engine cover into a dissolve, then opens an iris through the clutch and matches the gearbox output shaft to the front sprocket with a soft wipe. An amber ring follows one link towards the rear sprocket. The last cut continues the wheel movement directly. All three transitions use frames inside the existing timeline, before caption compositing. The separate gear preview keeps its original camera and rotation.

### Job files

Completed previews contain only `video.mp4` and `Assets/`. The latter contains job.json, timing.json, subtitulos.srt and all WAV files. The output field in job.json is relative to the job root. Reuse, retakes and resume accept the job number for both layouts. Existing jobs retain their layout until organized.

To organize completed jobs in place, run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\organize-video.ps1 -Jobs "001,002"`. The script checks the entire selection before moving support files, refuses collisions and leaves the MP4 untouched. It is safe to repeat.

### Piloto de dos minutos · ¿Qué se suelta al apretar el clutch?

Ejecuta desde la raíz del proyecto tras reconstruir el renderer.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\clutch-preview.ps1
```

El guion de `engine/clutch_pilot.py` contiene 30 intervenciones. El montaje usa el perfil local Samuel energético y conserva los WAV originales. Tras medir el audio adapta el tempo sin recortar palabras, reserva 100 ms al inicio de cada intervención y distribuye el sobrante en las pausas. Si la relación inicial de tempo queda fuera de 0,70 a 1,35, revisa los WAV en Assets. El objetivo es 5 760 000 muestras mono a 48 kHz y 3600 fotogramas a 30 fps. Los subtítulos se calculan después del ajuste. La duración de cada intervención depende de la locución.

El renderer guarda temporalmente los fotogramas JPEG en su propio sistema de archivos. Deja varios GB libres en Docker. Tras un fallo de render con narración completa puedes añadir `-Resume 003`. Para repetir las frases 12 y 21 usa `-Reuse 003 -Retake "12,21"`. Sustituye 003 por el número real de este piloto.

**Criterio visual para nuevas historias.** Cada componente que se explica debe tener geometría 3D propia, con su punto de montaje, eje y movimiento. La gráfica 2D se reserva para rótulos, indicadores y apoyos. Antes de aprobar un episodio, comprobar que se identifica cada pieza, se ve cómo encaja y se entiende qué cambia en funcionamiento.

El modelo didáctico es genérico. Cuatro discos de fricción alternan con tres de acero. Las distancias, velocidades y colores se exageran y se abre una ventana virtual en la campana para ver el deslizamiento. Se omiten los elementos de fijación y el mecanismo de accionamiento. No representa el despiece de un modelo comercial específico.
