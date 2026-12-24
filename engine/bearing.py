"""Render the original two-shot Blender bearing study on CPU."""
import argparse
import math
import os
import subprocess
import tempfile
from pathlib import Path

BALLS, PITCH, RADIUS = 10, 1.6, .35
FRAMES = 180


def pose(frame):
    if not 0 <= frame < FRAMES:
        raise ValueError("Outside animation")
    t = frame/30
    def smooth(x):
        x = min(1,max(0,x))
        return x*x*(3-2*x)
    shot = int(frame >= 90)
    gap = 2.55*(1-smooth((t-.55)/2.1))
    orbit = -.65+.42*t
    elevation = .34+.36*smooth((t-1)/2)+.64*smooth((t-3)/3)
    distance = 14.2-1.35*smooth(t/3) if not shot else 9+4.2*smooth((t-3)/2.8)
    spin = max(0,t-2.7)*math.pi*1.2
    travel = spin*(PITCH-RADIUS)/(2*PITCH)
    return shot, orbit, elevation, distance, gap, spin, travel


def blender(*args):
    subprocess.run(["blender","-b","--factory-startup","--disable-autoexec",
                    "-t","5","--python-exit-code","1","-P",
                    str(Path(__file__).with_name("bearing_scene.py")),"--",*map(str,args)],
                   check=True,env=dict(os.environ,LIBGL_ALWAYS_SOFTWARE="1"))


def model_for(manager):
    """Create once, then validate the same immutable collection on retries."""
    relative = "assets/library/bearing-v1.blend"
    path = manager.files.root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp)/"bearing.blend"
            blender("build", staged)
            try:
                os.link(staged, path)
            except FileExistsError:
                pass
    _, record = manager.register({
        "slug": "bearing-v1", "kind": "model", "name": "Radial bearing",
        "storage_path": relative, "tags": ["bearing", "mechanics"],
        "blender_datablock_type": "collection", "blender_datablock_name": "Bearing",
    })
    version = record["version"]
    if not manager.validate(record["asset"]["id"],version["version"])["valid"]:
        raise ValueError("Bearing validation failed")
    print("Both shots use asset_version_id", version["id"], flush=True)
    return path, version["id"]


def encode(folder, output, overwrite=False):
    from PIL import Image
    from engine.motion import Canvas, backdrop, render_frames

    def frame(i,w,h):
        c = Canvas(w,h)
        c.image.paste(backdrop(w,h))
        for k in range(7):
            c.circle(270,480,320+k*65+i*.13,None,"#203c51",.7)
        with Image.open(folder/f"{i:04}.png") as im:
            if im.size != (w,h) or im.mode != "RGBA":
                raise ValueError("Expected full-size RGBA")
            c.image.paste(im,(0,0),im)
        if 92 <= i < 175:
            c.text(270,148,"El aro interior gira",27,"cyan",anchor="mm")
            c.text(270,804,"El exterior queda fijo",23,"white",anchor="mm")
        return c.image

    return render_frames(output,frame,FRAMES,overwrite=overwrite)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--standalone", action="store_true")
    mode.add_argument("--check-catalog", action="store_true")
    parser.add_argument("--overwrite",action="store_true")
    parser.add_argument("--output",type=Path,
                        default=Path("/workspace/outputs/blender/rodamiento-v1.mp4"))
    args = parser.parse_args()
    if not args.standalone:
        from engine.assets import AssetManager
        manager = AssetManager.from_environment()
        if args.check_catalog:
            first = model_for(manager)
            if model_for(manager) != first:
                raise RuntimeError("The catalog returned different versions")
            print("Bearing reuse OK", first[1])
            return
    if args.output.exists() and not args.overwrite:
        raise FileExistsError(args.output)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if args.standalone:
            path = folder/"bearing.blend"
            blender("build",path)
        else:
            path, _ = model_for(manager)
        blender("render",path,folder,1080)
        print(encode(folder,args.output,args.overwrite))


if __name__ == "__main__":
    main()
