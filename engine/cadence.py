"""Match levels and top up short pauses on individually spoken preview lines."""
from array import array
from math import cos, log10, pi, sqrt
from statistics import median
import sys
import wave

from engine.narration import assemble, pcm_frames
from engine.voice_preview import SAMPLE_RATE

MS = SAMPLE_RATE // 1000
LEAD_MS = 100


def read(path):
    count = pcm_frames(path)
    with wave.open(str(path), "rb") as stream:
        samples = array("h", stream.readframes(count))
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def quiet(samples, reverse=False):
    """Count contiguous quiet 10 ms windows, capped at half a second."""
    size = 10 * MS
    for i in range(min(50, len(samples)//size)):
        start = len(samples)-(i+1)*size if reverse else i*size
        if sum(v*v for v in samples[start:start+size]) >= size*520**2:
            return i*10
    return min(50, len(samples)//size)*10


def soften(samples, gain):
    for reverse in (False,True):
        # Preserve consonants at active edges. Longer tapers only touch quiet tails.
        limit = 65 if reverse else 20
        n = min(len(samples)//2, MS*max(3,min(limit,quiet(samples,reverse))))
        for i in range(n):
            k = -1-i if reverse else i
            samples[k] = round(samples[k]*(.5-.5*cos(pi*i/n)))
    return array("h",(round(v*gain) for v in samples))


def prepare(folder, rows, *, target_ms=None):
    tracks = [read(folder/row["storage_path"]) for row in rows]
    levels = [sqrt(sum(v*v for v in track)/len(track)) for track in tracks]
    target = median(levels)
    heads = [quiet(track) for track in tracks]
    tails = [quiet(track,True) for track in tracks]
    cooked = []
    for i,(row,track,level) in enumerate(zip(rows,tracks,levels)):
        gain = 1.
        if level > 100 and target > 100:
            gain = min(30000/max(map(abs,track)), max(.75,min(1.41,target/level)))
        gap = 0
        if i+1 < len(rows) and min(level,levels[i+1]) > 100:
            desired = 360 if row["spoken_text"].rstrip().endswith(("?","!")) else 270
            gap = max(0, desired-tails[i]-heads[i+1])
        pcm = array("h", [0]) * (MS*LEAD_MS)
        pcm.extend(soften(track,gain))
        pcm.extend([0]*(MS*gap))
        if sys.byteorder != "little":
            pcm.byteswap()
        name = f"paced-{i+1}.wav"
        with wave.open(str(folder/name),"wb") as stream:
            stream.setparams((1,2,SAMPLE_RATE,0,"NONE","not compressed"))
            stream.writeframes(pcm.tobytes())
        cooked.append(dict(row,storage_path=name,added_pause_ms=gap,lead_ms=LEAD_MS,
                           gain_db=round(20*log10(gain),2)))
    if target_ms is not None:
        fit_duration(folder,cooked,target_ms)
    return assemble(folder,cooked,folder)


def fit_duration(folder, rows, target_ms):
    """Fit spoken PCM only. Preserve the onset, gaps and complete dry recordings."""
    import subprocess
    lead = MS*LEAD_MS
    gaps = [MS*r["added_pause_ms"] for r in rows]
    paths = [folder/r["storage_path"] for r in rows]
    available = MS*target_ms-len(rows)*lead-sum(gaps)
    speech = [read(p)[lead:pcm_frames(p)-gap] for p,gap in zip(paths,gaps)]
    total = sum(map(len,speech))
    if available <= 0 or not .70 <= total/available <= 1.35:
        raise ValueError("Review unusually long or short dry takes in Assets before rendering")
    # atempo is approximate. Re-run from originals on overshoot, never cut a tail.
    tempo = total/available
    for _ in range(4):
        tracks = []
        for samples in speech:
            raw = subprocess.check_output([
                "ffmpeg","-nostdin","-v","error","-f","s16le","-ar",str(SAMPLE_RATE),
                "-ac","1","-i","-","-af",f"atempo={tempo:.9f}","-f","s16le","-"
            ],input=samples.tobytes())
            if not raw or len(raw)%2:
                raise ValueError("Invalid stretched PCM")
            tracks.append(raw)
        actual = sum(len(t)//2 for t in tracks)
        if actual <= available:
            break
        tempo *= (actual+MS*5*len(rows))/available
    else:
        raise ValueError("Unable to fit narration without clipping speech")
    extra, remainder = divmod(available-actual,len(rows))
    for i,(row,path,raw,gap) in enumerate(zip(rows,paths,tracks,gaps)):
        pad = extra+int(i<remainder)
        row.update(tempo=tempo,fit_padding_samples=pad)
        with wave.open(str(path),"wb") as stream:
            stream.setparams((1,2,SAMPLE_RATE,0,"NONE","not compressed"))
            stream.writeframes(bytes(2*lead)+raw+bytes(2*(gap+pad)))
