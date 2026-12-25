"""Phase 6.4. Match local visuals to a measured narration take."""
import argparse
import json
import os
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from engine.captions import load_cues, paint
from engine.motion import Canvas, FPS, WIDTH, HEIGHT, backdrop, render_frames
from engine.voice_preview import SAMPLE_RATE, to_ms


@dataclass(frozen=True)
class Shot:
    start: int
    stop: int
    caption: str

    @property
    def count(self):
        return self.stop-self.start


def timeline(manifest, samples):
    duration = to_ms(samples)
    scenes = manifest["scenes"]
    if not 1 <= len(scenes) <= 100 or manifest["duration_ms"] != duration:
        raise ValueError("Manifest and PCM duration disagree")
    shots = []
    ms = start = 0
    for n, item in enumerate(scenes,1):
        end = item["end_ms"]
        if (item["position"] != n or item["start_ms"] != ms or type(end) is not int
                or not 0 < end-ms <= 60000 or item["duration_ms"] != end-ms
                or not isinstance(item["subtitle_text"],str)):
            raise ValueError(f"Invalid scene boundary at position {n}")
        stop = (end*FPS+500)//1000
        if n == len(scenes):
            stop = (samples*FPS+SAMPLE_RATE-1)//SAMPLE_RATE
        if stop <= start:
            raise ValueError("Scene shorter than one display frame")
        shots.append(Shot(start,stop,item["subtitle_text"]))
        ms, start = end, stop
    if ms != duration:
        raise ValueError("Incomplete timeline")
    return shots


def read_take(folder):
    if (folder/"Assets"/"timing.json").is_file():
        folder = folder/"Assets"
    audio = folder/"narracion.wav"
    with wave.open(str(audio),"rb") as stream:
        if stream.getparams()[:3] != (1,2,SAMPLE_RATE):
            raise ValueError("Expected mono PCM16 at 48 kHz")
        samples = stream.getnframes()
        if not samples:
            raise ValueError("Empty WAV")
        stream.setpos(samples-1)
        if len(stream.readframes(1)) != 2:
            raise ValueError("Truncated WAV")
    return audio,timeline(json.loads((folder/"timing.json").read_text(encoding="utf-8")),samples)


def clutch(folder, shots):
    if len(shots)!=3 or shots[1].caption or "clutch" not in shots[0].caption.lower():
        raise ValueError("Use the three-shot clutch test take or supply --clips")
    subprocess.run(["blender","-b","--factory-startup","--disable-autoexec","-t","5",
                    "--python-exit-code","1","-P",str(Path(__file__).with_name("clutch_scene.py")),
                    "--",str(folder),*(str(s.count) for s in shots)],
                   check=True,env=dict(os.environ,LIBGL_ALWAYS_SOFTWARE="1"))


def clips_to_frames(folder,shots,clips):
    if len(clips)!=len(shots):
        raise ValueError("Provide one local visual clip per scene, including silence")
    for shot,clip in zip(shots,clips):
        if not clip.is_file() or clip.suffix.lower() != ".mp4":
            raise ValueError("Expected a local MP4")
        # Sample by frame index so even a one-frame source fills its slot.
        frames = int(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
            "-count_frames","-show_entries","stream=nb_read_frames","-of","csv=p=0",str(clip.resolve())]))
        if frames < 1:
            raise ValueError("Empty clip")
        filters = (f"settb=AVTB,setpts=N*{shot.count}*1000000/({frames}*{FPS}),"
                   f"tpad=stop_mode=clone:stop_duration={shot.count/FPS+1},fps={FPS}:round=up,"
                   f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
                   f"crop={WIDTH}:{HEIGHT},setsar=1")
        subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(clip.resolve()),
                        "-map","0:v:0","-an","-vf",filters,"-frames:v",str(shot.count),
                        "-start_number",str(shot.start),str(folder/"%05d.png")],check=True)


def assemble(folder, audio, shots, output, captions=True, marks=None, automatic=None, sfx_gain=0, visual=None):
    timings = automatic
    if captions and timings is None:
        manifest = json.loads(audio.with_name("timing.json").read_text(encoding="utf8"))
        timings = load_cues(audio, manifest, marks)
    def draw(i,w,h):
        c = Canvas(w,h)
        k = next(j for j,s in enumerate(shots) if i<s.stop)
        if visual is not None:
            shot = shots[k]
            progress = (i-shot.start)/max(1,shot.count-1)
            c.image.paste(visual(k,progress,w,h))
        else:
            c.image.paste(backdrop(w,h))
            with Image.open(folder/f"{i:05}.png") as im:
                if im.size != (w,h):
                    raise ValueError("Unexpected render dimensions")
                c.image.paste(im,(0,0),im if im.mode=="RGBA" else None)
        if captions:
            paint(c,shots[k].caption,timings[k],i)
        return c.image

    if sfx_gain:
        from engine.sound import mix
        audio = mix(audio, folder/"mix.wav", shots, sfx_gain)
    video = render_frames(folder/"silent.mp4",draw,shots[-1].stop)
    staged = folder/"mux.mp4"
    subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(video),"-i",str(audio),
                    "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac",
                    "-b:a","160k","-movflags","+faststart",str(staged)],check=True)
    streams = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams",
                                                  "-of","json",str(staged)]))["streams"]
    v,a = streams
    if ((v["codec_name"],v["width"],v["height"],v["r_frame_rate"],int(v["nb_frames"]))
            != ("h264",WIDTH,HEIGHT,f"{FPS}/1",shots[-1].stop)
            or a["codec_name"]!="aac" or abs(float(v["duration"])-float(a["duration"]))>1/FPS+.001):
        raise ValueError("Unexpected output format or A/V drift")
    if output.exists():
        raise FileExistsError(output)
    os.link(staged,output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--take",type=Path,required=True)
    parser.add_argument("--clips",type=Path,nargs="+")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--no-captions",action="store_true")
    group.add_argument("--auto-align", action="store_true", help="Estimate Spanish words locally instead of using saved marks")
    group.add_argument("--marks",type=Path)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--clutch-sfx", type=float, nargs="?", const=1., default=0.,
                        help="Enable clutch effects with optional gain (0 to 2)")
    args = parser.parse_args()
    if not 0 <= args.clutch_sfx <= 2 or (args.clips and args.clutch_sfx):
        parser.error("Use --clutch-sfx [0..2] only on the built-in Blender clutch")
    output = args.output or Path("/workspace/outputs/video")/(args.take.name+".mp4")
    if output.suffix.lower()!=".mp4" or output.exists():
        parser.error("Choose a new MP4 path")
    audio,shots = read_take(args.take)
    automatic = None
    if args.auto_align:
        from engine.alignment import align
        manifest = json.loads((audio.parent/"timing.json").read_text(encoding="utf8"))
        automatic = align(audio, manifest)
    print("Frames per shot:",[s.count for s in shots],flush=True)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        if args.clips:
            clips_to_frames(folder,shots,args.clips)
        else:
            clutch(folder,shots)
        print(assemble(folder,audio,shots,output,not args.no_captions,args.marks,automatic,args.clutch_sfx))


if __name__ == "__main__":
    main()
