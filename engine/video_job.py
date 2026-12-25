"""Offline preview jobs. Narration and rendering run in separate containers."""
import argparse
import json
import os
from pathlib import Path

from engine.clutch_pilot import SCRIPT as CLUTCH

PROFILE = "samuel-energetico-v1"
ORIGINAL = (
    "Parce, ¿cuántas vueltas tiene que dar este engranaje para que el otro dé una?",
    "Fíjate en la flecha. Cuando uno gira, el otro va al revés.",
    "Mira este diente. Al avanzar, empuja al que tiene enfrente.",
    "El pequeño tiene doce dientes. El grande tiene veinticuatro.",
    "Ahora sigue los puntos blancos. Dos vueltas del pequeño, una del grande.",
)


SCRIPT = (
    "A ver, parce, ¿cuántas vueltas tiene que dar este engranaje para que el otro dé una?",
    "Ahora fíjate en las flechas. Cuando uno gira, el otro va al revés.",
    "Y mira este diente. Al avanzar, empuja al que tiene enfrente.",
    "El pequeño tiene doce dientes. El grande tiene veinticuatro en total.",
    ORIGINAL[4],
)


MOTO = (
    "Si el motor ya está girando, ¿por qué la moto sigue quieta?",
    "En primera, al soltar el clutch, los discos se aprietan.",
    "La fricción transmite el giro a los engranajes de la caja.",
    "De ahí, el piñón mueve la cadena y la cadena gira la corona.",
    "Y como la corona va unida a la rueda, ¡arrancamos, parce!",
)



STORIES = {"gears": SCRIPT, "moto": MOTO, "clutch": CLUTCH}


def validate(lines, story="gears"):
    if story == "clutch":
        if tuple(lines) != CLUTCH:
            raise ValueError("Unexpected clutch script")
        return
    if story == "moto":
        if tuple(lines) != MOTO:
            raise ValueError("Unexpected motorcycle script")
        return
    if story != "gears":
        raise ValueError("Unknown story")
    if len(lines) != len(SCRIPT) or any(
        line not in (old, new) for line, old, new in zip(lines, ORIGINAL, SCRIPT)
    ):
        raise ValueError("Unexpected gear script")


def assets(folder):
    """Legacy jobs stored all narration files alongside the video."""
    return folder/"Assets" if (folder/"Assets").is_dir() else folder


def create_assets(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"Assets").mkdir()
    return folder/"Assets"


def save(folder, state, **fields):
    temp = folder / "state.tmp"
    temp.write_text(json.dumps(dict(state=state, **fields), indent=2)+"\n", encoding="utf8")
    os.replace(temp,folder/"job.json")


def voice(folder, provider=None, *, source=None, retake=(), story="gears"):
    from engine.cadence import prepare
    from engine.pocket_voice import PocketProvider
    from shutil import copyfile
    script = STORIES[story]
    if source is not None:
        source = assets(source)
        prior = json.loads((source/"timing.json").read_text(encoding="utf8"))["scenes"]
        validate([row["subtitle_text"] for row in prior], story)
        if not retake or not set(retake) <= set(range(1,len(script)+1)):
            raise ValueError(f"Choose shot numbers 1 through {len(script)}")
    elif retake:
        raise ValueError("Provide a source for retakes")
    folder = create_assets(folder)
    save(folder,"narrating")
    profile = dict(profile_key=PROFILE, provider="pocket-tts", rate="+0%", pitch="+0Hz", preview_tail=True)
    try:
        speak = provider or PocketProvider(PROFILE)
        rows = []
        for i,text in enumerate(script,1):
            path = folder/f"shot-{i}.wav"
            if source is not None and i not in retake:
                text = prior[i-1]["subtitle_text"]
                copyfile(source/path.name,path)
            else:
                speak(text.replace("clutch","cloch"),profile,path)
            rows.append(dict(position=i, subtitle_text=text,spoken_text=text.replace("clutch","cloch"),
                             spoken_word_timing=[],storage_path=path.name,
                             provider="pocket-tts",voice_profile=PROFILE))
        manifest = prepare(folder,rows,target_ms=120000 if story=="clutch" else None)
        save(folder,"ready",duration_ms=manifest["duration_ms"])
        print("Voice duration (ms):",manifest["duration_ms"])
    except Exception as exc:
        save(folder,"failed",stage="voice",error=str(exc))
        raise


def reuse(source, folder, *, story="gears"):
    """Build a new preview from the original dry takes, never a previous mix."""
    from engine.cadence import prepare
    from shutil import copyfile
    source = assets(source)
    data = json.loads((source/"timing.json").read_text(encoding="utf8"))
    rows = data["scenes"]
    validate([row["subtitle_text"] for row in rows], story)
    folder = create_assets(folder)
    try:
        save(folder,"preparing")
        for i,row in enumerate(rows,1):
            name = f"shot-{i}.wav"
            copyfile(source/name,folder/name)
            row.update(storage_path=name,spoken_word_timing=[])
        manifest = prepare(folder,rows,target_ms=120000 if story=="clutch" else None)
        save(folder,"ready",duration_ms=manifest["duration_ms"])
    except Exception as exc:
        save(folder,"failed",stage="prepare",error=str(exc))
        raise


def render(folder, *, auto=True, story="gears"):
    from engine.pipeline import read_take, assemble
    from tempfile import TemporaryDirectory
    output = folder/"video.mp4"
    if output.exists():
        raise FileExistsError(output)
    folder = assets(folder)
    lock = folder/"render.lock"
    lock.mkdir()
    try:
        audio,shots = read_take(folder)
        validate([s.caption for s in shots], story)
        save(folder,"rendering",frames=shots[-1].stop)
        manifest = json.loads((folder/"timing.json").read_text(encoding="utf8"))
        times = [()] * len(shots)
        if auto:
            from engine.alignment import align
            times = align(audio,manifest)
        with TemporaryDirectory(dir=folder) as tmp:
            from engine.sound import mix
            with TemporaryDirectory() as scratch:
                if story == "clutch":
                    from engine.clutch_pilot import visuals, effects
                    draw = visuals(Path(scratch), shots)
                    events = effects(shots)
                elif story == "moto":
                    from engine.moto import visuals, effects
                    draw = visuals(Path(scratch), shots)
                    events = effects(shots)
                else:
                    from engine.ratio import draw, contacts
                    events = contacts(shots)
                mixed = mix(audio,Path(tmp)/"mix.wav",shots,events=events)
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
    parser.add_argument("--reuse",type=Path,help="Render a new folder using dry WAVs")
    parser.add_argument("--retake",help="Comma-separated shots to synthesize again")
    parser.add_argument("--story",choices=list(STORIES),default="gears")
    args = parser.parse_args()
    if args.retake is not None:
        if args.stage != "voice" or not args.reuse:
            parser.error("--retake needs voice and --reuse")
        voice(args.folder,story=args.story,source=args.reuse,retake=[int(n) for n in args.retake.split(",")])
        raise SystemExit(0)
    if args.reuse:
        if args.stage != "render":
            parser.error("--reuse requires render")
        reuse(args.reuse,args.folder,story=args.story)
    (voice if args.stage=="voice" else render)(args.folder,story=args.story)
