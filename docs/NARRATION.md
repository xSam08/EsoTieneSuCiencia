# Narration — voice audition (phase 3, step 1)

The production voice has not been selected. The first reversible experiment
uses a disposable Compose service, `narration-preview`, under the
`voice-preview` profile. It does not start with the default stack and does not
connect to the production database, mount credentials, or register assets.

Microsoft lists Gonzalo (Colombia) and Lorenzo (Chile) as Spanish male neural voices:
https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support

The audition client is the open-source edge-tts package, not the official
Azure Speech SDK. It uses an online service and the package's license does
not grant rights to that service or its output. Availability, production
terms and commercial publication rights must be checked separately before
selecting a production provider. No paid account, API key or posting is
configured here. The command requires a deliberate online opt-in and sends
only the four built-in sample lines, not database content.

## Run the experiment

From the repository root:

```powershell
docker compose run --rm --build --no-deps narration-preview --allow-online
```

The first run builds a small Python/FFmpeg image and downloads its
dependencies. Normal Compose startup is unchanged. The audition needs an
internet connection to the synthesis provider. It can fail if the online
service is unavailable; it will not silently switch to a different voice.

Open the generated output folder:

```powershell
explorer.exe .\outputs\voice-preview
```

Each run creates a uniquely named `prueba-...` folder containing three
settings of the same voice:

| Folder | Rate | Pitch |
| --- | --- | --- |
| 01-natural | +0% | +0Hz |
| 02-dinamica | +12% | +0Hz |
| 03-grave-dinamica | +12% | -5Hz |

## Deep voice comparison

The first audition was accepted technically on Windows. The preferred first
candidate is dynamic Gonzalo at +12% rate and -5 Hz pitch, with a request for
a slightly lower pitch and a Chilean Lorenzo alternative. The final voice
remains undecided. Compare both voices at two pitches with identical lines:

```powershell
docker compose run --rm --build --no-deps narration-preview --allow-online --comparison graves
```

| Folder | Voice | Rate | Pitch |
| --- | --- | --- | --- |
| 01-gonzalo-grave | es-CO-GonzaloNeural | +12% | -5Hz |
| 02-gonzalo-mas-grave | es-CO-GonzaloNeural | +12% | -9Hz |
| 03-lorenzo-grave | es-CL-LorenzoNeural | +12% | -5Hz |
| 04-lorenzo-mas-grave | es-CL-LorenzoNeural | +12% | -9Hz |

Existing auditions are not overwritten. The original command still generates
the original three presets. Pitch is a tonal adjustment, not an emotional
style control. Later provider evaluations (e.g. ElevenLabs) may explore
expressiveness; no integration or paid service is configured yet.

Listen to each `narracion.wav`. Each folder also contains four individual
scene WAV files, `subtitulos.srt` with canonical spelling, and `timing.json`
with spoken input, caption text and measured scene durations in milliseconds.
The root `comparacion.json` compares every variant in the selected audition.

FFmpeg decodes each provider result into 48 kHz mono PCM WAV. Exact sample
counts are the source of the concatenated timeline; durations outside the
3–5 second editorial target are flagged, never artificially padded or
truncated. Subtitle cues cover the whole spoken shot, not individual words.
There is no word alignment, automatic subtitle layout, persistent voice
profile or database audio registration yet. Candidate pronunciation is
not verified until a human listens.

## Verification

```powershell
docker compose up -d --build
docker compose exec renderer python3 -m unittest discover -s tests -v
```

Unit tests use synthetic PCM fixtures; they test sample timing, canonical
caption preservation and cleanup, not actual voice quality or online
availability. The owner must listen to the real audition before the
next iteration. If the sample isn't natural enough, compare other providers
(including offline options) before committing to one.
