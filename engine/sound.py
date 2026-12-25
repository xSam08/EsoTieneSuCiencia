"""Local mono Foley for the seven-plate Blender clutch. No external assets."""
from array import array
from dataclasses import dataclass
from math import exp, sin, pi, tau
from random import Random
import sys
import wave

from engine.motion import FPS
from engine.voice_preview import SAMPLE_RATE as RATE


@dataclass(frozen=True)
class Event:
    frame: int
    kind: str
    seconds: float
    gain: float
    pitch: float


def clutch_events(shots):
    if len(shots) != 3 or shots[1].caption or "clutch" not in shots[0].caption.lower():
        raise ValueError("Clutch sound needs the three-shot clutch preview")
    middle = shots[1]

    def at(p):
        return middle.start + min(middle.count-1, round(middle.count*p))

    # Plate spacing follows sin(pi*p)**2. Speed peaks at 1/4 and 3/4.
    sweep = middle.count / FPS * .46
    events = [Event(0, "strike", .39, .26, 240),
              Event(at(.02), "air", sweep, .27, 1),
              Event(at(.52), "air", sweep, .31, -1),
              Event(middle.stop, "strike", .38, .34, 165)]
    for i, p in enumerate((.075, .112, .155, .82, .869, .918, .965)):
        events.append(Event(at(p), "strike", .115, .085 + .013*(i%3), 520+53*i))
    return sorted(events, key=lambda e: e.frame)


def waveform(event, seed):
    rng = Random(seed)
    n = max(1, round(event.seconds * RATE))
    low = high = 0.
    for i in range(n):
        t, p = i/RATE, i/n
        noise = rng.uniform(-1, 1)
        if event.kind == "air":
            sweep = p if event.pitch > 0 else 1-p
            low += (.025+.07*sweep)*(noise-low)
            high += (.008+.02*sweep)*(noise-high)
            yield (low-high)*sin(pi*p)**2
        else:
            # Short contact transient, then inharmonic steel resonances.
            x = tau*event.pitch*t
            ring = (.46*sin(x)*exp(-9*p) + .24*sin(2.73*x)*exp(-6*p)
                    + .14*sin(5.39*x)*exp(-5*p) + .08*sin(8.21*x)*exp(-14*p))
            snap = .62*noise*exp(-490*t)
            yield (snap+ring)*min(1,i/30,(n-i)/150)


def mix(source, output, shots, gain=1.0, *, events=None):
    if not 0 <= gain <= 2:
        raise ValueError("Expected SFX gain between 0 and 2")
    clutch = events is None
    if clutch:
        events = clutch_events(shots)
    with wave.open(str(source), "rb") as src:
        if src.getparams()[:3] != (1,2,RATE):
            raise ValueError("Expected mono PCM16 at 48 kHz")
        pcm = array("h", src.readframes(src.getnframes()))
    if sys.byteorder != "little":
        pcm.byteswap()
    left, right = (round(f*RATE/FPS) for f in (shots[1].start, shots[1].stop)) if clutch else (0,0)
    if right >= len(pcm):
        raise ValueError("Missing final shot audio")
    effects = array("f", [0]) * len(pcm)
    for seed, event in enumerate(events):
        offset = round(event.frame*RATE/FPS)
        for i, sample in enumerate(waveform(event, seed), offset):
            if i >= len(pcm):
                break
            effects[i] += sample * event.gain
    for i, fx in enumerate(effects):
        if not fx:
            continue
        # Anticipate the voice returning and leave the original PCM untouched.
        room = max(0., min(1., (i-left)/(.08*RATE), (right-i)/(.07*RATE)))
        delta = round(fx * gain * (.38+.62*room) * 32767)
        headroom = max(0, 31000-abs(pcm[i]))
        pcm[i] += max(-headroom, min(headroom, delta))
    if sys.byteorder != "little":
        pcm.byteswap()
    with output.open("xb") as handle, wave.open(handle,"wb") as dest:
        dest.setparams((1,2,RATE,0,"NONE","not compressed"))
        dest.writeframes(pcm.tobytes())
    return output
