"""Canonical captions with optional measured or reviewed word intervals."""
import hashlib
import json
import re
from pathlib import Path

from engine.motion import FPS, font


def normalize(text):
    return re.sub(r"[^\w]", "", text.casefold())


def cues(audio, manifest, review=None):
    rows = manifest["scenes"]
    if review is not None:
        with audio.open("rb") as f:
            digest = hashlib.file_digest(f,"sha256").hexdigest()
        if review["audio_sha256"] != digest:
            raise ValueError("Word marks belong to a different take")
        if len(review["scenes"]) != len(rows):
            raise ValueError("Missing reviewed scene")
    result = []
    for i,row in enumerate(rows):
        tokens = row["subtitle_text"].split()
        if review is not None:
            marked = review["scenes"][i]
            if marked["caption"] != row["subtitle_text"]:
                raise ValueError("Reviewed caption changed")
            times = marked["intervals"]
        else:
            words = row.get("spoken_word_timing",[])
            if not words or [normalize(w["text"]) for w in words] != [normalize(t) for t in tokens]:
                result.append(())
                continue
            times = [(w["start_ms"],w["end_ms"]) for w in words]
        previous = row["start_ms"]
        if len(times) != len(tokens):
            raise ValueError("Word count mismatch")
        for start,end in times:
            if not (type(start) is int and type(end) is int and previous <= start < end <= row["end_ms"]):
                if review is not None:
                    raise ValueError("Invalid reviewed word interval")
                times = []
                break
            previous = end
        result.append(tuple(map(tuple,times)))
    return result


def load_cues(audio, manifest, path=None):
    if path is None:
        path = Path(__file__).with_name("clutch_marks.json")
        if not path.exists():
            return cues(audio, manifest)
        data = json.loads(path.read_text(encoding="utf8"))
        with audio.open("rb") as f:
            if data["audio_sha256"] != hashlib.file_digest(f,"sha256").hexdigest():
                return cues(audio, manifest)
    else:
        data = json.loads(path.read_text(encoding="utf8"))
    return cues(audio, manifest, data)


def paint(c, caption, times, frame):
    words = caption.split()
    if not words:
        return
    ms = frame*1000/FPS
    active = next((i for i,(a,b) in enumerate(times) if a<=ms<b),None)
    # Fit measured text widths. Untimed text must remain entirely visible.
    for size in range(42,15,-1):
        face = font(round(size*c.scale))
        lines = [[]]
        for i,w in enumerate(words):
            if lines[-1] and face.getlength(" ".join(words[lines[-1][0]:i+1]))>444*c.scale:
                lines.append([])
            lines[-1].append(i)
        if max(face.getlength(w) for w in words)<=444*c.scale and (times or len(lines)<=2):
            break
    else:
        raise ValueError("Caption exceeds safe area; split the scene")
    if times and len(lines)>2:
        current = max((i for i,(a,b) in enumerate(times) if a<=ms),default=0)
        page = next(j//2 for j,line in enumerate(lines) if current in line)
        lines = lines[2*page:2*page+2]
    for j,line in enumerate(lines):
        y = (144+(j-(len(lines)-1)/2)*size*1.16)*c.scale
        space = face.getlength(" ")
        widths = [face.getlength(words[i]) for i in line]
        x = (c.image.width-sum(widths)-space*(len(line)-1))/2
        for i,width in zip(line,widths):
            color = "#ffc961" if i==active else "#fffaf2"
            c.draw.text((round(x),round(y)),words[i],anchor="lm",font=face,fill=color,
                        stroke_width=max(1,round(2*c.scale)),stroke_fill="#071722")
            x += width+space
