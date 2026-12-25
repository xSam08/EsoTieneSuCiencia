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


def prepare(folder, rows):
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
    return assemble(folder,cooked,folder)
