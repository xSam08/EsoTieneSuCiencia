"""Rear drive, viewed from the chain side. Distances in design pixels."""
from math import acos, cos, sin, sqrt, tau
import os
from pathlib import Path
import subprocess

from PIL import Image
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
        cam = Camera(lerp(42,0,t),-42,lerp(.87,1.72,t))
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
    disc(157-travel*.035,-220,76,"#ffb85b")
    for layer,col in enumerate(("#365566","#213e54","#132a40")):
        for j in range(-7,9):
            x = 171*j-travel*.045*(layer+1)
            y = -168+layer*89+58*sin(j*13+layer)
            poly([(x-230,242),(x,y),(x+290,242)],col)
    poly([(-500,242),(900,242),(900,700),(-500,700)],"#101b2a")
    line([(-500,245),(900,245)],"blue",4)
    for j in range(-3,6):
        x = j*260-travel%260
        poly([(x,311),(x+119,311),(x+109,323),(x-12,323)],"amber")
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

    def draw(index,p,w,h):
        if index == 1:
            image = backdrop(w,h).copy()
            with Image.open(folder/f"{round(p*(count-1)):05}.png") as plate:
                image.paste(plate,(0,0),plate)
            return image
        if index == 2:
            return gears(1,p,w,h)
        angle = (0 if index==0 else tau*p if index==3 else tau*(1+p+.5*p*p))
        return drive(index,p,angle,w,h)
    return draw
