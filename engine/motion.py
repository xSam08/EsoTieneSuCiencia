"""Original, deterministic 2D/2.5D motion graphics primitives and proof renderer."""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, FPS = 1080, 1920, 30
COLORS = {
    "background": "#101D2B", "panel": "#192C3B", "grid": "#203445",
    "ink": "#0A1420", "white": "#F6F1E6", "muted": "#AEC4CC",
    "cyan": "#5CE0D2", "amber": "#FFC25C", "blue": "#3D867F",
    "ochre": "#A76428",
}
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")


def clamp(value):
    return max(0.0, min(1.0, value))


def ease(value):
    t = clamp(value)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


@lru_cache(maxsize=64)
def font(size, bold=True):
    return ImageFont.truetype(str(FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


@dataclass(frozen=True)
class Camera:
    """World coordinates use a 540x960 design canvas. UI stays in screen space."""
    x: float = 270
    y: float = 480
    zoom: float = 1.0

    def point(self, x, y):
        return (270 + (x - self.x) * self.zoom, 480 + (y - self.y) * self.zoom)


class Canvas:
    def __init__(self, width=WIDTH, height=HEIGHT):
        if width <= 0 or height <= 0 or width * 16 != height * 9:
            raise ValueError("Canvas must have positive 9:16 dimensions")
        self.image = Image.new("RGB", (width, height), COLORS["background"])
        self.draw = ImageDraw.Draw(self.image)
        self.scale = width / 540

    def p(self, xy):
        return tuple(round(v * self.scale) for v in xy)

    def color(self, value):
        return COLORS.get(value, value)

    def line(self, points, fill, width=2):
        self.draw.line([self.p(p) for p in points], fill=self.color(fill),
                       width=max(1, round(width * self.scale)), joint="curve")

    def polygon(self, points, fill):
        self.draw.polygon([self.p(p) for p in points], fill=self.color(fill))

    def rect(self, box, fill, radius=0, outline=None, width=1):
        self.draw.rounded_rectangle(self.p(box), radius=round(radius * self.scale),
                                    fill=self.color(fill) if fill else None,
                                    outline=self.color(outline) if outline else None,
                                    width=max(1, round(width * self.scale)))

    def circle(self, x, y, r, fill, outline=None, width=1):
        self.draw.ellipse(self.p((x-r, y-r, x+r, y+r)), fill=self.color(fill) if fill else None,
                          outline=self.color(outline) if outline else None,
                          width=max(1, round(width * self.scale)))

    def text(self, x, y, value, size, fill="white", bold=True, anchor="lt"):
        self.draw.text(self.p((x, y)), value, font=font(max(1, round(size*self.scale)), bold),
                       fill=self.color(fill), anchor=anchor)

    def arrow(self, start, end, fill="cyan", width=3, head=10):
        x, y = end
        a = math.atan2(y-start[1], x-start[0])
        self.line([start, end], fill, width)
        self.polygon([end, (x-head*math.cos(a-.55), y-head*math.sin(a-.55)),
                      (x-head*math.cos(a+.55), y-head*math.sin(a+.55))], fill)

    def arc_arrow(self, x, y, radius, start, sweep, fill):
        points = [(x+radius*math.cos(start+sweep*i/40),
                   y+radius*math.sin(start+sweep*i/40)) for i in range(41)]
        self.line(points, fill, 3)
        self.arrow(points[-3], points[-1], fill, 3, 12)


def gear_outline(teeth, radius, angle):
    """Sample mirrored involute flanks with a small running clearance."""
    if teeth < 6 or radius <= 0:
        raise ValueError("Invalid gear geometry")
    pitch = math.tau / teeth
    module = 2 * radius / teeth
    pressure = math.radians(25)
    base = radius * math.cos(pressure)
    root = radius - 1.22 * module
    flank = []
    for i in range(9):
        r = lerp(max(root, base), radius + module, i/8)
        alpha = math.acos(min(1, base/r))
        half = pitch*.245 + math.tan(pressure)-pressure - (math.tan(alpha)-alpha)
        flank.append((half, r))
    profile = [(-.5*pitch, root), (-flank[0][0], root)]
    profile.extend((-a, r) for a, r in flank)
    profile.extend(reversed(flank))
    profile.append((flank[0][0], root))
    return [(r*math.cos(angle+i*pitch+a), r*math.sin(angle+i*pitch+a))
            for i in range(teeth) for a, r in profile]


@dataclass(frozen=True)
class Gear:
    x: float
    y: float
    radius: float
    teeth: int
    fill: str
    side: str

    def paint(self, c, cam, angle):
        x, y = cam.point(self.x, self.y)
        z = cam.zoom
        r = self.radius*z
        outline = gear_outline(self.teeth, r, angle)
        gold = self.fill == "amber"
        light = "#ffe3a6" if gold else "#adfff1"
        dark = "#7b391d" if gold else "#13555d"
        for offset, color in ((8, dark), (5, self.side), (0, light), (1.8, self.fill)):
            c.polygon([(x+u, y+v+offset*z) for u,v in outline], color)
        c.circle(x, y, r*.74, self.side, light, z*1.5)
        c.circle(x, y+4*z, r*.70, "ink")
        c.circle(x, y+4*z, r*.65, "#193649")
        c.circle(x, y, r*.58, None, "#24465b", z)
        for i in range(6):
            a = angle+i*math.tau/6
            u, v = math.cos(a), math.sin(a)
            for d, color in ((4*z, dark), (0, self.fill)):
                c.line([(x,y+d), (x+r*.72*u,y+d+r*.72*v)], color, r*.115)
            c.circle(x+r*.49*u,y+r*.49*v,r*.024,self.side)
        c.circle(x,y,r*.305,dark)
        c.circle(x,y,r*.28,self.fill,light,1.6*z)
        c.circle(x,y,r*.19,"ink")
        c.circle(x,y,r*.14,"#688398","#b2c9cf",1.5*z)
        c.polygon([(x+r*.077*math.cos(angle+i*math.pi/3),
                    y+r*.077*math.sin(angle+i*math.pi/3)) for i in range(6)], "ink")


AXIS = math.radians(70)
DRIVER = Gear(188, 275, 106, 12, "cyan", "blue")
DRIVEN = Gear(188+318*math.cos(AXIS), 275+318*math.sin(AXIS), 212, 24, "amber", "ochre")
TOTAL_FRAMES = 12*FPS


def locate(frame):
    if not 0 <= frame < TOTAL_FRAMES:
        raise ValueError("Frame outside proof timeline")
    i, offset = divmod(frame, 2*FPS)
    return i, offset/FPS


def gear_angles(seconds):
    # Integrate a smooth speed ramp into and out of the slow-motion shot.
    t = seconds-7
    u = clamp((abs(t)-1)/2)
    extra = 2*(u**3 - .5*u**4) + max(0, abs(t)-3)
    a = .48*t + math.copysign((math.tau-.48)*extra, t)
    return AXIS+a, AXIS+math.pi/24-a/2


def tooth(angle):
    return (DRIVER.x+109*math.cos(angle), DRIVER.y+109*math.sin(angle))


def camera_at(seconds):
    if not 0 <= seconds <= 12:
        raise ValueError("Time outside camera track")
    x, y = tooth(gear_angles(seconds)[0])
    follow = ease(seconds-5)*ease(9-seconds)
    # Interpolate the magnification geometrically for the long pullbacks.
    keys = [(0, 324, 189, 4.6), (1.7, 188, 215, 3.1),
            (3.85, 272, 463, .94), (5.75, 224, 375, 6.7),
            (8, 224, 375, 6.7), (10, 272, 463, .94), (12, 272, 463, .94)]
    for left, right in zip(keys, keys[1:]):
        if seconds <= right[0]:
            p = ease((seconds-left[0])/(right[0]-left[0]))
            cx, cy = (lerp(a,b,p) for a,b in zip(left[1:3], right[1:3]))
            return Camera(lerp(cx,x,follow), lerp(cy,y,follow),
                          left[3]*(right[3]/left[3])**p)


@lru_cache(maxsize=2)
def backdrop(width, height):
    glow = Image.radial_gradient("L").resize((width,height))
    return Image.composite(Image.new("RGB",(width,height),"#071322"),
                           Image.new("RGB",(width,height),"#28516a"), glow)


def background(c, cam):
    c.image.paste(backdrop(*c.image.size))
    for depth, color in ((.16,"#213e51"), (.4,"#315469")):
        z = cam.zoom**depth
        for i in range(-7, 9):
            x = 270+(i*83+(270-cam.x)*depth)*z
            y = 480+(i*83+(480-cam.y)*depth)*z
            c.line([(x,0),(x,960)],color,.55)
            c.line([(0,y),(540,y)],color,.55)
            for j in range(-4,5):
                u = 270+(j*83+(270-cam.x)*depth)*z
                c.circle(u,y,1.6*z,"#53778a")
    for gear in (DRIVER, DRIVEN):
        x,y = cam.point(gear.x,gear.y)
        c.circle(x,y+18*cam.zoom,(gear.radius+6)*cam.zoom,"#0b2032")


def frame_image(frame, width=WIDTH, height=HEIGHT):
    shot, _ = locate(frame)
    seconds = frame/FPS
    c = Canvas(width,height)
    cam = camera_at(seconds)
    background(c,cam)
    a,b = gear_angles(seconds)
    for gear, angle, initial in zip((DRIVER, DRIVEN), (a, b), gear_angles(10)):
        gear.paint(c,cam,angle)
        x,y = cam.point(gear.x,gear.y)
        r = gear.radius*cam.zoom
        # Keep the witness mark tied to the same tooth throughout.
        phase = angle-initial-math.pi/2
        c.circle(x+r*.79*math.cos(phase),y+r*.79*math.sin(phase),
                 cam.zoom*7,"ink","white",2*cam.zoom)
    if 5.45 < seconds < 8.55:
        x,y = cam.point(*tooth(a))
        size = ease((seconds-5.45)*3)*ease((8.55-seconds)*3)
        c.circle(x,y,15*size,"white","ink",3)
        c.circle(x,y,25*size,None,"white",2)
    if shot == 5:
        for gear, start, sweep in ((DRIVER,-2.83,2.35),(DRIVEN,-.31,-2.35)):
            x,y = cam.point(gear.x,gear.y)
            c.arc_arrow(x,y,gear.radius*.52*cam.zoom,start,sweep,"white")
    if shot == 5:
        for y,label,color in ((108,"2 vueltas","cyan"),(848,"1 vuelta","amber")):
            c.text(270,y+3,label,35,"ink",anchor="mm")
            c.text(270,y,label,35,color,anchor="mm")
    return c.image


def render_proof(output, *, width=WIDTH, height=HEIGHT, overwrite=False):
    return render_frames(output, frame_image, TOTAL_FRAMES, width=width, height=height,
                         overwrite=overwrite)


def render_frames(output, draw_frame, count, *, width=WIDTH, height=HEIGHT, overwrite=False):
    """Stream frames from a visual template through the shared atomic encoder."""
    if type(count) is not int or count < 1:
        raise ValueError("Expected a positive frame count")
    output = Path(output)
    if output.suffix.lower() != ".mp4":
        raise ValueError("Output must be an MP4")
    if output.exists() and not overwrite:
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "proof.mp4"
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
               "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-threads", "2",
               "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(staged)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
            try:
                for n in range(count):
                    process.stdin.write(draw_frame(n, width, height).tobytes())
                process.stdin.close()
                if process.wait():
                    raise RuntimeError("FFmpeg encoding failed")
            except BaseException:
                process.kill()
                process.wait()
                raise
        if output.exists() and not overwrite:
            raise FileExistsError(output)
        os.replace(staged, output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path("/workspace/outputs/motion/engranajes-v3.mp4"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    print(f"Motion proof complete: {render_proof(args.output, overwrite=args.overwrite)}")


if __name__ == "__main__":
    main()
