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
    """Stylized tooth geometry, not a manufacturing-grade involute."""
    if teeth < 6 or radius <= 0:
        raise ValueError("Invalid gear geometry")
    pitch = math.tau / teeth
    return [(r * math.cos(angle + pitch*(i+f)),
             r * math.sin(angle + pitch*(i+f)))
            for i in range(teeth)
            for f, r in ((-.5, radius - 2.2*radius/teeth), (-.26, radius - 2.2*radius/teeth),
                         (-.17, radius + 2*radius/teeth), (.17, radius + 2*radius/teeth),
                         (.26, radius - 2.2*radius/teeth), (.5, radius - 2.2*radius/teeth))]


@dataclass(frozen=True)
class Gear:
    x: float
    y: float
    radius: float
    teeth: int
    fill: str
    side: str

    def paint(self, canvas, camera, angle):
        x, y = camera.point(self.x, self.y)
        r = self.radius * camera.zoom
        outline = gear_outline(self.teeth, r, angle)
        # Three layers create an orthographic 2.5D bevel.
        for depth, color in ((11, "ink"), (7, self.side), (0, self.fill)):
            canvas.polygon([(x+px, y+py+depth*camera.zoom) for px, py in outline], color)
        canvas.circle(x, y, r*.69, self.side)
        canvas.circle(x, y, r*.61, "panel", self.fill, 2)
        for i in range(3):
            a = angle + i*math.tau/3
            canvas.circle(x+r*.42*math.cos(a), y+r*.42*math.sin(a), r*.075, self.fill)
        canvas.circle(x, y, r*.19, self.fill)
        canvas.circle(x, y, r*.095, "ink")


def mascot(canvas, x, y):
    """Chispa: an original little laboratory instrument, not a human avatar."""
    canvas.rect((x-18, y-13, x+18, y+13), "cyan", 6)
    canvas.rect((x-12, y-8, x+12, y+8), "ink", 3)
    canvas.circle(x-5, y-1, 2, "cyan")
    canvas.circle(x+5, y-1, 2, "cyan")
    canvas.line([(x-4,y+4),(x,y+6),(x+4,y+4)], "cyan", 1.5)
    canvas.line([(x,y-13),(x+5,y-20)], "cyan", 2)
    canvas.circle(x+5,y-21,3,"amber")


@dataclass(frozen=True)
class Shot:
    title: tuple[str, str]
    detail: str
    duration: int = 4


SHOTS = (
    Shot(("¿Cómo se mueve", "un engranaje?"), "Un diente empuja al siguiente."),
    Shot(("Giran en sentido", "contrario"), "El movimiento cambia de dirección."),
    Shot(("El doble de dientes,", "la mitad de velocidad"), "2 vueltas de entrada = 1 de salida."),
)
DRIVER = Gear(174, 447, 61, 12, "cyan", "blue")
DRIVEN = Gear(357, 447, 122, 24, "amber", "ochre")
TOTAL_FRAMES = sum(s.duration for s in SHOTS) * FPS


def locate(frame):
    if not 0 <= frame < TOTAL_FRAMES:
        raise ValueError("Frame outside proof timeline")
    for i, shot in enumerate(SHOTS):
        count = shot.duration * FPS
        if frame < count:
            return i, frame / FPS
        frame -= count
    raise AssertionError("Unreachable")


def gear_angles(seconds):
    # One input revolution / 2 sec, output has twice as many teeth.
    a = seconds * math.pi
    return a, -a/2 + math.pi/24


# Time, world focus X and Y, magnification. Keep the focus at screen (270, 431).
CAMERA_KEYS = (
    (0, 285, 447, 1), (.6, 285, 447, 1),
    (2.5, 235, 447, 2.25), (3.35, 235, 447, 2.25),
    (4.8, 185, 447, 1.65), (5.25, 185, 447, 1.65),
    (7.45, 350, 447, 1.65), (7.9, 350, 447, 1.65),
    (9.35, 285, 447, 1), (12, 285, 447, 1),
)


def camera_at(seconds):
    for left, right in zip(CAMERA_KEYS, CAMERA_KEYS[1:]):
        if left[0] <= seconds <= right[0]:
            progress = ease((seconds-left[0]) / (right[0]-left[0]))
            x, y, zoom = (lerp(a, b, progress) for a, b in zip(left[1:], right[1:]))
            return Camera(x, y + 49/zoom, zoom)
    raise ValueError("Time outside camera track")


def background(canvas):
    for x in range(24, 540, 24):
        for y in range(24, 960, 24):
            canvas.circle(x, y, .8, "grid")
    canvas.rect((35, 274, 505, 667), "panel", 24)
    canvas.rect((35, 274, 505, 667), None, 24, "grid", 2)


def frame_image(frame, width=WIDTH, height=HEIGHT):
    i, t = locate(frame)
    shot = SHOTS[i]
    c = Canvas(width, height)
    background(c)
    # Stable header and lower caption-safe band. Only world geometry moves.
    mascot(c, 61, 100)
    c.text(88, 89, "ESO TIENE SU CIENCIA", 15)
    c.line([(43, 129), (487, 129)], "grid", 2)
    c.text(43, 160, shot.title[0], 30)
    c.text(43, 198, shot.title[1], 28, "cyan")
    c.text(43, 242, ("TRANSMISIÓN", "DIRECCIÓN", "RELACIÓN")[i], 12, "muted")
    camera = camera_at(frame / FPS)
    # Clip moving world geometry before compositing the fixed teaching overlays.
    world = Canvas(width, height)
    world.image.paste(COLORS["panel"], (0, 0, width, height))
    a, b = gear_angles(frame / FPS)
    for gear, angle in ((DRIVER, a), (DRIVEN, b)):
        gear.paint(world, camera, angle)
        # One unique witness mark makes complete revolutions easy to count.
        x, y = camera.point(gear.x, gear.y)
        radius = gear.radius * camera.zoom
        world.circle(x + radius*.76*math.cos(angle), y + radius*.76*math.sin(angle),
                     radius*.045, "ink")
    if i == 1:
        for gear, start, sweep in ((DRIVER, -2.85, 1.95), (DRIVEN, -.33, -1.67)):
            x, y = camera.point(gear.x, gear.y)
            world.arc_arrow(x, y, gear.radius*.5*camera.zoom, start, sweep, "white")
    viewport = c.p((37, 276, 503, 586))
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).rounded_rectangle(c.p((37, 276, 503, 665)), round(22*c.scale), fill=255)
    c.image.paste(world.image.crop(viewport), viewport, mask.crop(viewport))
    if i == 0:
        x, y = camera.point(DRIVER.x+DRIVER.radius, DRIVER.y)
        c.circle(x, y, 12+2*math.sin(t*math.tau), None, "white", 2)
        c.line([(x, y-16), (x, 327), (155, 327)], "white", 2)
        c.rect((68, 297, 171, 337), "ink", 8)
        c.text(79, 310, "Contacto", 15)
    c.text(174, 598, "ENTRADA", 12, "cyan", anchor="mt")
    c.text(357, 598, "SALIDA", 12, "amber", anchor="mt")
    if i == 2:
        c.text(174, 621, "2 vueltas", 19, anchor="mt")
        c.text(357, 621, "1 vuelta", 19, anchor="mt")
    else:
        c.text(174, 621, "12 dientes", 17, anchor="mt")
        c.text(357, 621, "24 dientes", 17, anchor="mt")
    c.rect((42, 698, 498, 768), "ink", 12)
    c.rect((42, 698, 47, 768), "cyan", 2)
    c.text(62, 733, shot.detail, 17, anchor="lm")
    c.rect((43, 811, 497, 815), "grid", 2)
    c.rect((43, 811, 43+454*(frame+1)/TOTAL_FRAMES, 815), "cyan", 2)
    return c.image


def render_proof(output, *, width=WIDTH, height=HEIGHT, overwrite=False):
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
                for n in range(TOTAL_FRAMES):
                    process.stdin.write(frame_image(n, width, height).tobytes())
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
                        default=Path("/workspace/outputs/motion/engranajes-v2.mp4"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    print(f"Motion proof complete: {render_proof(args.output, overwrite=args.overwrite)}")


if __name__ == "__main__":
    main()
