"""Offline preview jobs. Narration and rendering run in separate containers."""
import argparse
import json
import os
from pathlib import Path

PROFILE = "samuel-energetico-v1"
SCRIPT = (
    "Parce, ¿cuántas vueltas tiene que dar este engranaje para que el otro dé una?",
    "Fíjate en la flecha. Cuando uno gira, el otro va al revés.",
    "Mira este diente. Al avanzar, empuja al que tiene enfrente.",
    "El pequeño tiene doce dientes. El grande tiene veinticuatro.",
    "Ahora sigue los puntos blancos. Dos vueltas del pequeño, una del grande.",
)


def save(folder, state, **fields):
    temp = folder / "state.tmp"
    temp.write_text(json.dumps(dict(state=state, **fields), indent=2)+"\n", encoding="utf8")
    os.replace(temp,folder/"job.json")


def voice(folder, provider=None):
    from engine.cadence import prepare
    from engine.pocket_voice import PocketProvider
    folder.mkdir(parents=True, exist_ok=False)
    save(folder,"narrating")
    profile = dict(profile_key=PROFILE, provider="pocket-tts", rate="+0%", pitch="+0Hz")
    try:
        speak = provider or PocketProvider(PROFILE)
        rows = []
        for i,text in enumerate(SCRIPT,1):
            path = folder/f"shot-{i}.wav"
            speak(text,profile,path)
            rows.append(dict(position=i, subtitle_text=text,spoken_text=text,
                             spoken_word_timing=[],storage_path=path.name,
                             provider="pocket-tts",voice_profile=PROFILE))
        manifest = prepare(folder,rows)
        save(folder,"ready",duration_ms=manifest["duration_ms"])
        print("Voice duration (ms):",manifest["duration_ms"])
    except Exception as exc:
        save(folder,"failed",stage="voice",error=str(exc))
        raise


def reuse(source, folder):
    """Build a new preview from the original dry takes, never a previous mix."""
    from engine.cadence import prepare
    from shutil import copyfile
    data = json.loads((source/"timing.json").read_text(encoding="utf8"))
    rows = data["scenes"]
    if tuple(row["subtitle_text"] for row in rows) != SCRIPT:
        raise ValueError("Expected original gear script")
    folder.mkdir(parents=True, exist_ok=False)
    try:
        save(folder,"preparing")
        for i,row in enumerate(rows,1):
            name = f"shot-{i}.wav"
            copyfile(source/name,folder/name)
            row.update(storage_path=name,spoken_word_timing=[])
        manifest = prepare(folder,rows)
        save(folder,"ready",duration_ms=manifest["duration_ms"])
    except Exception as exc:
        save(folder,"failed",stage="prepare",error=str(exc))
        raise


def render(folder, *, auto=True):
    from engine.pipeline import read_take, assemble
    from engine.ratio import draw
    from tempfile import TemporaryDirectory
    output = folder/"video.mp4"
    if output.exists():
        raise FileExistsError(output)
    lock = folder/"render.lock"
    lock.mkdir()
    try:
        audio,shots = read_take(folder)
        if tuple(s.caption for s in shots) != SCRIPT:
            raise ValueError("Unexpected shot list for the gear preview")
        save(folder,"rendering",frames=shots[-1].stop)
        manifest = json.loads((folder/"timing.json").read_text(encoding="utf8"))
        times = [()] * len(shots)
        if auto:
            from engine.alignment import align
            times = align(audio,manifest)
        with TemporaryDirectory(dir=folder) as tmp:
            from engine.sound import mix
            from engine.ratio import contacts
            mixed = mix(audio,Path(tmp)/"gears.wav",shots,events=contacts(shots))
            assemble(Path(tmp),mixed,shots,output,automatic=times,visual=draw)
        save(folder,"complete",frames=shots[-1].stop,duration_ms=manifest["duration_ms"],
             output=output.name,shots=[dict(start=s.start,stop=s.stop,words=len(t))
                                      for s,t in zip(shots,times)])
        print(output)
    except Exception as exc:
        save(folder,"failed",stage="render",error=str(exc))
        raise
    finally:
        lock.rmdir()


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["voice","render"])
    parser.add_argument("folder",type=Path)
    parser.add_argument("--reuse",type=Path,help="Render a new folder using five dry WAVs")
    args = parser.parse_args()
    if args.reuse:
        if args.stage != "render":
            parser.error("--reuse requires render")
        reuse(args.reuse,args.folder)
    (voice if args.stage=="voice" else render)(args.folder)
