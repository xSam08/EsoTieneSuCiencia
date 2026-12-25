"""Five shots of one continuously meshed pair, paced by scene boundaries."""
from math import pi, tau, cos, sin
from engine.motion import (Canvas, Camera, DRIVER, DRIVEN, AXIS, background,
                           ease, lerp, tooth)


def phase(index, p):
    # Exactly two driver turns in the final shot, with a hold at each end.
    return tau * (-3.25, -2.25, -1.25, -1, 0)[index] + tau * (
        1, 1, .25, 1, 2)[index] * ease((p-.05)/.9)


def draw(index, p, width, height, *, transmission=False):
    c = Canvas(width, height)
    angle = phase(index, p) * (-1 if transmission else 1)
    a = AXIS + angle
    b = AXIS + pi/24 - angle/2
    x, y = tooth(a)
    t = ease(p)
    if index == 0:
        camera = Camera(lerp(222,188,t),275,lerp(4,1.92,t))
    elif index == 1:
        camera = Camera(lerp(188,268,t),lerp(275,435,t),1.92*(.92/1.92)**t)
    elif index == 2:
        camera = Camera(x,y,lerp(3.3,5,t))
    else:
        camera = Camera(268,435,.92)
    if transmission:
        # Centre the output shaft for the match to the chain drive.
        u = ease((p-.63)/.37)
        camera = Camera(lerp(camera.x,DRIVEN.x,u),lerp(camera.y,DRIVEN.y,u),
                        camera.zoom+.32*u)
    background(c,camera)
    if transmission:
        for wheel in (DRIVER,DRIVEN):
            x0,y0 = camera.point(wheel.x,wheel.y)
            z = camera.zoom
            for pad,col in ((72,"ink"),(65,"#476479"),(59,"panel"),(30,"ink")):
                c.circle(x0,y0,(wheel.radius+pad)*z,col)
            for j in range(12):
                phi = AXIS+tau*j/12
                if abs(cos(phi-AXIS))>.87:
                    continue
                radius = (wheel.radius+45)*z
                sx,sy = x0+radius*cos(phi),y0+radius*sin(phi)
                c.circle(sx,sy,9*z,"ink","muted",2*z)
                c.line([(sx-4*z,sy),(sx+4*z,sy)],"blue",2*z)
    for gear,rotation,offset,direction in ((DRIVER,a,angle,1),(DRIVEN,b,-angle/2,-1)):
        if transmission:
            direction *= -1
        gear.paint(c,camera,rotation)
        u,v = camera.point(gear.x,gear.y)
        r = gear.radius*camera.zoom
        mark = offset-pi/2
        c.circle(u+r*.8*cos(mark),v+r*.8*sin(mark),9*camera.zoom,"white","ink",2)
        if index == 1 and p>.08:
            c.arc_arrow(u,v,.51*r,-pi/2,direction*ease((p-.08)*3)*3.9,"white")
        if index == 3:
            for j in range(round(gear.teeth*t)):
                h = rotation+tau*j/gear.teeth
                c.circle(u+r*cos(h),v+r*sin(h),4,"ink","white",1)
        if index in (3,4):
            value = gear.teeth if index==3 else int(abs(offset)/tau+1e-7)
            c.circle(u,v,30,"ink",gear.fill,2)
            c.text(u,v,str(value),31,gear.fill,anchor="mm")
            if index==4:
                c.arc_arrow(u,v,.55*r,-pi/2,direction*4.4,"white")
    if index == 2:
        c.circle(270,480,41,None,"white",3)
        c.circle(270,480,7,"white","ink",2)
    return c.image


def contacts(shots):
    from engine.sound import Event
    events = []
    for index,shot in enumerate(shots):
        previous = phase(index,0)
        for frame in range(shot.start,shot.stop):
            p = (frame-shot.start)/max(1,shot.count-1)
            angle = phase(index,p)
            if int(round(angle/tau*12,8)//1) != int(round(previous/tau*12,8)//1):
                events.append(Event(frame,"strike",.068,.14 if index==2 else .065,
                                    350+17*(len(events)%4)))
            previous = angle
    return events
