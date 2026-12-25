"""Rear drive, viewed from the chain side. Distances in design pixels."""
from math import acos, cos, sin, sqrt, tau
import os
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFilter
from engine.motion import Canvas, Camera, backdrop, ease, lerp, FPS
from engine.ratio import draw as gears
from engine.sound import Event

R, r, D = 96, 42, 400
A = acos((R-r)/D)
L = sqrt(D*D-(R-r)**2)
LOOP = 2*L + 2*A*r + (tau-2*A)*R


def chain(s):
    """Arc length around the two common external tangents and pitch circles."""
    s %= LOOP
    if s < L:
        return R*cos(A)+s*sin(A), -R*sin(A)+s*cos(A)
    s -= L
    if s < 2*A*r:
        a = s/r-A
        return D+r*cos(a), r*sin(a)
    s -= 2*A*r
    if s < L:
        return D+r*cos(A)-s*sin(A), r*sin(A)+s*cos(A)
    a = A+(s-L)/R
    return R*cos(a), R*sin(a)


def drive(index, p, angle, width, height):
    c = Canvas(width,height)
    c.image.paste(backdrop(width,height))
    t = ease(p)
    if index == 0:
        push = ease((p-.25)/.75)
        cam = Camera(lerp(48,536,push),lerp(-42,-104,push),
                     .85+.15*t+1.94*push**2)
    elif index == 3:
        cam = Camera(400*(1-ease((p-.12)/.74)), -42*t-54*sin(p*tau/2),
                     1.72+.68*(1-t)-.83*sin(p*tau/2))
    else:
        cam = Camera(lerp(0,60,t),-42,lerp(1.72,.86,t))
    pt, z = cam.point, cam.zoom

    def disc(x,y,size,color):
        c.circle(*pt(x,y),size*z,color)

    def line(points,color,size):
        c.line([pt(*v) for v in points],color,size*z)

    def poly(points,color):
        c.polygon([pt(*v) for v in points],color)

    travel = angle*242
    # The distant ridge slides more slowly than the buildings and asphalt.
    for i in range(52):
        y = -620+i*10
        col = tuple(round(lerp(a,b,(i/51)**1.6)) for a,b in
                    zip((12,28,48),(224,119,75)))
        poly([(-600,y),(1000,y),(1000,y+11),(-600,y+11)],col)
    disc(157-travel*.035,-220,76,"#ffbd70")
    for j in range(7):
        x = (j*281-travel*.05)%1600-500
        line([(x,-355+j*23),(x+125,-355+j*23)],"#c47a68",3)
    for layer,col in enumerate(("#365566","#213e54","#132a40")):
        for j in range(-7,9):
            x = 171*j-travel*.045*(layer+1)
            y = -168+layer*89+58*sin(j*13+layer)
            poly([(x-230,242),(x,y),(x+290,242)],col)
    for j in range(37):
        x = (j*51-travel*.19)%1887-550
        y = 62+42*sin(7*j)+24*cos(j*4)
        poly([(x,y),(x+47,y),(x+47,242),(x,242)],"#112337")
        for row in range(3):
            for k in range(3):
                a,b = x+7+k*12,y+12+row*15
                line([(a,b),(a+6,b)],"#ca945b" if (row+j+3*k)%7==0 else "#2c4559",5)
    for j in range(14):
        x = 132*j-travel*.53%132-490
        line([(x,196),(x,242)],"panel",9)
    line([(-550,196),(1050,196)],"#597184",6)
    poly([(-500,242),(900,242),(900,700),(-500,700)],"#101b2a")
    line([(-500,245),(900,245)],"blue",4)
    for j in range(-3,6):
        x = j*260-travel%260
        poly([(x,311),(x+119,311),(x+109,323),(x-12,323)],"amber")
    for j in range(28):
        x = (j*269-travel*1.16)%1500-440
        y = 267+j*7
        line([(x,y),(x+31+j*3,y)],"#243449",2)
    line([(-160,244),(159,244)],"ink",8)
    # Cast wheel with offset paired spokes and a vented brake rotor.
    def polar(rad,a):
        return rad*cos(a),rad*sin(a)
    for radius,color,thickness in [(217,"ink",50),(219,"panel",26),
                                   (191,"muted",7),(182,"ink",16),(176,"cyan",3)]:
        c.circle(*pt(0,0),z*(radius+thickness/2),None,color,z*thickness)
    for j in range(48):
        a = angle+tau*j/48
        line([polar(232,a),polar(240,a+.036)],"#304153",4)
        if j%8 == 0:
            for k in (-1,1):
                line([(0,0),polar(98,a),polar(181,a+k*.21)],"ink",17)
                line([polar(65,a),polar(98,a),polar(181,a+k*.21)],"#487080",5)
    disc(0,0,128,"muted")
    disc(0,0,110,"panel")
    for j in range(32):
        disc(*polar(119,angle+j*tau/32),4,"ink")
    # Swingarm, spring, subframe and tail.
    line([(0,0),(380,-20)],"ink",56)
    line([(0,0),(380,-20)],"#496579",32)
    line([(99,-8),(233,-299)],"ink",30)
    for j in range(11):
        x,y = 118+j*10,-52-j*22
        line([(x-22,y-15),(x+23,y+5)],"amber",10)
    poly([(-202,-353),(94,-314),(284,-306),(455,-389),(540,-151),
          (364,-121),(181,-251),(-142,-299)],"ink")
    poly([(-195,-344),(101,-301),(320,-292),(237,-259),(-134,-313)],"cyan")
    line([(-191,-327),(-124,-311)],"#ff6249",10)
    # Engine casting, cooling fins and fasteners behind the output sprocket.
    line([(287,-271),(343,65),(629,68),(735,-254)],"ink",42)
    line([(287,-271),(343,65),(629,68),(735,-254)],"#436174",13)
    for j in range(10):
        x,y = 445+j*5,-330+j*17
        line([(x,y),(x+161,y-41)],"ink",16)
        line([(x,y),(x+161,y-41)],"muted",4)
    for rad,col in [(137,"ink"),(125,"#567282"),(118,"panel"),(97,"ink"),
                    (92,"blue"),(88,"panel"),(70,"#344c60"),(61,"ink")]:
        disc(536,-104,rad,col)
    for j in range(12):
        b = tau*j/12
        x,y = 536+108*cos(b),-104+108*sin(b)
        disc(x,y,8,"ink")
        disc(x,y,5,"muted")
        disc(x,y,2,"panel")
        a = b+tau*p*2
        line([(536+40*cos(a),-104+40*sin(a)),(536+56*cos(a),-104+56*sin(a))],
             "cyan" if j<3 else "blue",6)
    disc(536,-104,24,"muted")
    disc(536,-104,17,"panel")
    disc(D,0,87,"ink")
    disc(D,0,77,"panel")
    for x,rad,n,color in [(0,R,32,"amber"),(D,r,14,"cyan")]:
        a = angle*R/rad
        disc(x,0,rad-5,color)
        for j in range(n):
            b = a+j*tau/n
            disc(x+(rad-4)*cos(b),(rad-4)*sin(b),7,color)
        disc(x,0,rad*.78,"ink")
        for j in range(6):
            b = a+j*tau/6
            line([(x,0),(x+.81*rad*cos(b),.81*rad*sin(b))],color,rad*.19)
            disc(x+.39*rad*cos(b),.39*rad*sin(b),rad*.06,"white")
        disc(x,0,rad*.32,color)
        disc(x,0,rad*.23,"panel")
        disc(x,0,rad*.12,"muted")
    links = [chain(LOOP*j/66+angle*R) for j in range(66)]
    line(links+links[:1],"ink",17)
    line(links+links[:1],"muted",9)
    for j,v in enumerate(links):
        disc(*v,6,"white" if j%11 else "amber")
        disc(*v,3,"panel")
    # Follow one orange link along the lower run towards the rear wheel.
    if index == 3:
        distance = LOOP*22/66+angle*R
        u = (distance-L-2*A*r)/L
        x,y = links[22]
        radius = 17*sin(u*tau/2) if 0<u<1 else 0
        if radius>1:
            c.circle(*pt(x,y),radius*z,None,"amber",3*z)
    return c.image


def effects(shots):
    clutch = shots[1]
    events = [Event(0,"strike",.32,.18,105),
              Event(clutch.start,"air",clutch.count/FPS*.72,.28,1),
              Event(clutch.start+int(.72*clutch.count),"strike",.29,.25,180),
              Event(shots[4].start,"air",shots[4].count/FPS,.28,1)]
    for shot,n in zip(shots[2:],(12,32,48)):
        for j in range(n):
            events.append(Event(shot.start+shot.count*j//n,"strike",.065,
                                .075 if n==12 else .046,360+24*(j%3)))
    return sorted(events,key=lambda e:e.frame)


def visuals(folder, shots):
    count = shots[1].count
    subprocess.run(["blender","-b","--factory-startup","--disable-autoexec","-t","5",
                    "--python-exit-code","1","-P",str(Path(__file__).with_name("clutch_scene.py")),
                    "--",str(folder),"engage",str(count)],check=True,
                   env=dict(os.environ,LIBGL_ALWAYS_SOFTWARE="1"))

    def raw(index,p,w,h):
        if index == 1:
            image = casing(w,h,p)
            with Image.open(folder/f"{round(p*(count-1)):05}.png") as plate:
                image.paste(plate,(0,0),plate)
            return image
        if index == 2:
            return gears(1,p,w,h,transmission=True)
        angle = (0 if index==0 else tau*p if index==3 else tau*(1+p+.5*p*p))
        return drive(index,p,angle,w,h)
    return transitions(raw,shots)


def casing(w,h,p):
    c = Canvas(w,h)
    c.image.paste(backdrop(w,h))
    for r0 in (322,334,415,425,487):
        c.circle(270,480,r0,None,"#304d61",3)
    for j in range(84):
        a = tau*j/84
        def point(radius):
            return 270+radius*cos(a),480+radius*sin(a)
        c.line([point(350),point(394 if j%7 else 403)],"#36556a",6)
        if j%7 == 0:
            c.circle(*point(376),17,"ink","#517389",3)
            c.circle(*point(376),8,"panel","muted",2)
    # Opposing arrows indicate axial compression.
    for side in (-1,1):
        offset = 325-93*ease(p)
        for j in range(3):
            y = 480+side*(offset+21*j)
            c.line([(245,y),(270,y-side*12),(295,y)],"cyan" if j==0 else "blue",5)
    return c.image


def transitions(raw,shots):
    """Use existing frames on either side of a cut. Captions stay on the audio clock."""
    spans = [min(n,shots[i].count//2,shots[i+1].count//2)
             for i,n in enumerate((8,7,6))]

    def draw(index,p,w,h):
        frame = round(p*(shots[index].count-1))
        for i,n in enumerate(spans):
            delta = shots[index].start+frame-shots[i].stop
            if not -n <= delta < n:
                continue
            t = ease((delta+n+1)/(2*n+1))
            left = raw(i,p if index==i else 1,w,h)
            right = raw(i+1,p if index==i+1 else 0,w,h)
            if i == 0:
                return Image.blend(left,right,t)
            mask = Image.new("L",(w,h))
            brush = ImageDraw.Draw(mask)
            if i == 1:
                radius = t*h*.63
                brush.ellipse((w/2-radius,h/2-radius,w/2+radius,h/2+radius),255)
            else:
                x = (1.35-1.7*t)*w
                brush.polygon([(x-.25*w,0),(2*w,0),(2*w,h),(x+.25*w,h)],255)
            return Image.composite(right,left,mask.filter(ImageFilter.GaussianBlur(w*.043)))
        return raw(index,p,w,h)
    return draw
