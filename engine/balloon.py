"""Full-frame thermal lift study. Run with python3 -m engine.balloon."""
import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image

from engine.assets import AssetManager
from engine.motion import FPS, HEIGHT, WIDTH, Canvas, font, ease, lerp, render_frames
from engine.planning import parse_scenes

ACTIONS = ("valley", "burner", "lift", "ascent")


def catalog_plan(manager, asset_id, version):
    """Read only a pinned ready JSON plan, including dependency checks."""
    if manager.get(asset_id).get("archived_at"):
        raise ValueError("Archived plan")
    row = next((v for v in manager.versions(asset_id) if v["version"] == version), None)
    if (not row or row["status"] != "ready" or not row["storage_path"].endswith(".json")
            or row["size_bytes"] > 65536 or not manager.validate(asset_id, version)["valid"]):
        raise ValueError("Invalid motion plan version")
    data = (manager.files.root / row["storage_path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError("Plan changed after validation")
    return json.loads(data)


def timeline(plan):
    scenes = parse_scenes(plan)
    if [s["scene_spec"].get("action") for s in scenes] != list(ACTIONS):
        raise ValueError("Expected valley, burner, lift and ascent in order")
    for s in scenes:
        if (s["render_mode"] != "motion_2_5d" or s["assets"] or s["spoken_text"]
                or set(s["scene_spec"]) != {"action"} or s["planned_duration_ms"] < 1000):
            raise ValueError("Expected silent procedural 2.5D scenes of at least one second")
    # Round cumulative boundaries to avoid frame drift.
    frames = []
    elapsed = 0
    for index, s in enumerate(scenes):
        elapsed += s["planned_duration_ms"]
        length = round(elapsed*FPS/1000) - len(frames)
        frames.extend(index + n/length for n in range(length))
    return frames


@lru_cache(maxsize=2)
def sky(width, height):
    colors = ["#153865", "#337ba1", "#79c5ce", "#ffcf91", "#ff8863"]
    ramp = Image.new("RGB", (1, len(colors)))
    for i, color in enumerate(colors):
        ramp.paste(color, (0, i, 1, i+1))
    return ramp.resize((width, height), Image.Resampling.BILINEAR)


def valley(c, rise, pan, zoom):
    c.image.paste(sky(*c.image.size))
    sun = 535 + rise*.24
    for radius, color in ((83,"#ffda96"),(73,"#ffe6a5"),(62,"#fff5c7")):
        c.circle(427-pan*.1,sun,radius,color)
    for i in range(27):
        x = (i*179+47-pan*.09)%540
        y = (i*67+17)%313+rise*.1
        c.circle(x,y,.9+i%3*.3,"#c1e6ed")
    for layer, color in enumerate(("#ba8181","#835f76","#3c526b","#163d51","#0c2937")):
        d = (layer+1)*.2
        bottom = 585+layer*70+rise*d+(zoom-1)*d*110
        ridge = []
        for x in range(-10,561,5):
            v = x + pan*d + layer*269
            y = bottom+64*math.sin(v/95)+24*math.sin(v/36)+6*math.cos(v/9)
            ridge.append((x,y))
            if layer >= 3:
                h = (10+9*math.sin(x*14)**2)*(layer-2)
                c.polygon([(x-6,y+5),(x,y-h),(x+6,y+5)], color)
        c.polygon(ridge+[(560,1600),(-10,1600)],color)
    for x,y,w in ((28,240,82),(530,390,90),(88,622,117),(490,704,132)):
        cloud(c,x-pan*.45,y+rise*.65,w,"#fff0d4")


def cloud(c,x,y,w,color):
    for dx,r in ((-.7,.22),(-.32,.39),(.13,.49),(.55,.28),(.85,.14)):
        c.circle(x+dx*w,y-r*w*.5,w*r,color)
    c.rect((x-w,y-7,x+w,y+12),color,9)


def envelope(c, x, y, z, heat):
    # Latitude rings with curved seams keep the colored gores continuous.
    def point(t, a):
        radius = 188*math.sin(t)**.83*(1+.20*math.cos(t))
        return x+z*radius*math.sin(a), y+z*(228*(1-math.cos(t))+16*math.sin(t)*math.cos(a))

    def panel(lo, hi, left, right, color):
        points = []
        for j in range(25):
            points.append(point(lerp(lo,hi,j/24),left))
        for j in range(1,7):
            points.append(point(hi,lerp(left,right,j/6)))
        for j in range(1,25):
            points.append(point(lerp(hi,lo,j/24),right))
        for j in range(1,7):
            points.append(point(lo,lerp(right,left,j/6)))
        c.polygon(points,color)

    shades = ["#913446","#e79159","#ea4c3d","#ffba53","#fff0bb",
              "#ffc565","#ff6340","#ffb65c","#bc3941"]
    for i, color in enumerate(shades):
        a = (i/9-.5)*math.pi
        b = a+math.pi/9
        panel(0,2.91,a,b,color)
        for lo,hi in ((.65,.70),(1.79,1.86),(2.56,2.91)):
            panel(lo,hi,a,b,"#14384b" if i%2 else "#205366")
        panel(1.86,1.89,a,b,"#fff3ce")
        c.line([point(2.91*j/40,a) for j in range(41)],"#b34538",.7*z)
    for i in range(-3,4):
        a = i*math.pi/9
        c.polygon([point(1.1,a),point(1.32,a+.11),point(1.54,a),point(1.32,a-.11)],
                  "#15485a" if i%2==0 else "#fff8d8")
    c.rect((x-39*z,y+445*z,x+39*z,y+457*z),"#112d40",4*z)
    if heat:
        for i in range(3):
            c.line([(x+(i-1)*14*z+3*z*math.sin(j*.4+heat*7),
                     y+(444-j*1.5*heat)*z) for j in range(20)],"#ffbc42",2*z)


def balloon(c,x,y,z,time,heat):
    def p(u,v):
        return x+u*z,y+v*z

    def box(l,t,r,b,color,radius=2):
        c.rect((*p(l,t),*p(r,b)),color,radius*z)

    for sign in (-1,1):
        for anchor in (22,36):
            c.line([p(sign*anchor,451),p(sign*28,523)],"ink",2*z)
    envelope(c,x,y,z,heat)
    if heat:
        for k, color in enumerate(("#fb4c29","#ffb021","#fff8ad")):
            h = heat*(48+4*math.sin(42*time))*(1-.27*k)
            w = (12-3*k)*heat
            c.polygon([p(w*math.sin(j*math.pi/16)**.72*sign*(1-j/25)
                         +2*math.sin(j*.6+time*24)*j/16,484-j*h/16)
                       for sign in (-1,1) for j in (range(17) if sign==1 else range(16,-1,-1))],color)
    box(-29,483,29,486,"ink")
    box(-12,479,12,489,"#234356")
    box(-10,480,10,482,"#97c8cb")
    # Chispa rides in the basket.
    c.line([p(0,502),p(6,494)],"ink",1.7*z)
    c.circle(*p(6,494),2.5*z,"amber")
    box(-18,500,18,526,"cyan",6)
    box(-14,504,14,519,"ink",4)
    for dx in (-6,6):
        c.circle(*p(dx,510),2*z,"white")
    c.line([p(-3,514),p(0,516),p(3,514)],"cyan",1.2*z)
    box(-29,521,29,556,"#9e4824",6)
    for j in range(4):
        box(-27,526+j*7,27,530+j*7,"#eb9740")
    for dx in (-21,17):
        box(dx,521,dx+4,556,"#54332a")
    box(-33,519,33,526,"#5f3528")
    box(-32,519,32,521,"#ffc362")


def draw(t, width=WIDTH, height=HEIGHT):
    c = Canvas(width,height)
    close = ease((t-.52)/.72)*ease((2.22-t)/.67)
    rise = 390*ease((t-2.25)/1.95)
    z = (.97+close*3.4-.25*ease(t-3))
    x = 270+math.sin(2.4*t)*22*(1-close)
    y = lerp(540,440,ease(t/1.4))-z*lerp(278,464,close)-rise*.32
    valley(c,rise,55*t,z)
    heat = ease((t-1)*5)*ease((2.23-t)*3)
    balloon(c,x,y,z,t*3,heat)

    def label(cx,cy,value,size=29):
        c.draw.text(c.p((cx,cy)), value, font=font(round(size*c.scale)),
                    fill="white", anchor="mm", stroke_width=max(1,round(2.5*c.scale)),
                    stroke_fill=c.color("ink"))

    if 1.21 < t < 1.8:
        label(270,167,"Calor")

    if 2.23 < t < 3.02:
        length = ease((t-2.23)*6)*ease((3.02-t)*7)
        if length > .1:
            c.arrow((55,472),(55,472-232*length),"ink",12,26)
            c.arrow((55,472),(55,472-232*length),"cyan",7,19)
            c.arrow((485,472),(485,472+152*length),"ink",12,26)
            c.arrow((485,472),(485,472+152*length),"amber",7,19)
        label(106,108,"Empuje",25)
        label(423,675,"Peso",25)
    if 3.16 < t < 3.94:
        label(270,740,"El aire caliente",29)
        label(270,779,"es menos denso",29)
    if t > 3:
        for x0,y0 in ((20,340),(545,455)):
            cloud(c,x0+(1 if x0>270 else -1)*180*(1-ease((t-3)*3)),y0+740*(t-3),134,"#fff7e6")
    return c.image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path("/workspace/outputs/motion/globo-v1.mp4"))
    parser.add_argument("--overwrite",action="store_true")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--plan",type=Path,default=Path(__file__).with_suffix(".json"))
    source.add_argument("--catalog",type=int,nargs=2,metavar=("ASSET_ID","VERSION"))
    args = parser.parse_args()
    plan = (catalog_plan(AssetManager.from_environment(), *args.catalog)
            if args.catalog else json.loads(args.plan.read_text(encoding="utf-8")))
    frames = timeline(plan)
    print(render_frames(args.output, lambda i,w,h: draw(frames[i],w,h),
                        len(frames), overwrite=args.overwrite))


if __name__ == "__main__":
    main()
