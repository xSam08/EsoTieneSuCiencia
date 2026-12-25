"""Exploded wet clutch. Local Z is the common axis of rotation."""
import sys
from math import sin, cos, tau, pi
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.bearing_scene import ring
from engine.clutch_scene import wedge, smooth

SILVER = (.55,.68,.81)
DARK = (.09,.15,.24)
GOLD = (1,.42,.045)
BLUE = (.02,.72,.89)


def cylinder(name, inner, outer, bottom, top, color, parent=None):
    part = ring(name, [(inner,bottom),(outer,bottom),(outer,top),(inner,top)], color)
    part.parent = parent
    return part


def build():
    basket = cylinder("Campana",.43,2.51,-.59,-.31,DARK)
    cylinder("Borde",2.44,2.53,-.45,-.36,GOLD,basket)
    hub = cylinder("Cubo",.36,2.08,-.27,0,SILVER)
    cylinder("Centro",.36,.95,0,1.25,BLUE,hub)
    shaft = cylinder("Eje",.13,.36,-2.1,1.16,SILVER,hub)
    cylinder("Testigo",.13,.35,1.16,1.18,BLUE,shaft)
    ribs = []
    for j in range(12):
        a = j*tau/12
        ribs.append(wedge(basket,2.19,2.49,a+.18,tau/12-.22,-.32,1.95,SILVER))
        wedge(hub,.94,1.085,a+.18,tau/12-.22,0,1.25,BLUE)
        wedge(shaft,.34,.41,a,.12,-2.10,1.1,DARK)
    plates = []
    for i in range(7):
        outer = i%2 == 0
        color = GOLD if outer else SILVER
        part = cylinder("Friccion" if outer else "Acero",
                        1.18 if outer else 1.11,2.13 if outer else 2.05,
                        .03 if outer else 0,.15 if outer else .18,color)
        plates.append(part)
        for j in range(12):
            wedge(part,2.10 if outer else .97,2.43 if outer else 1.13,
                  j*tau/12,.14,.03,.12,color)
        if outer:
            for j in range(24):
                for z in (0,.15):
                    wedge(part,1.24,2.08,j*tau/24,.23,z,.03,(.61,.21,.032))
    lid = cylinder("Plato de presion",.43,2.065,0,.21,SILVER)
    cylinder("Reborde",1.75,1.98,.21,.27,DARK,lid)
    cylinder("Aro",1.81,1.92,.27,.29,GOLD,lid)
    springs = []
    for j in range(5):
        a = j*tau/5
        x,y = 1.14*cos(a),1.14*sin(a)
        seat = cylinder("Asiento",.18,.43,.21,.31,DARK,lid)
        seat.location.xy = x,y
        curve = bpy.data.curves.new("Muelle","CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = .043
        curve.bevel_resolution = 2
        line = curve.splines.new("POLY")
        line.points.add(144)
        for k,point in enumerate(line.points):
            b = k*tau/24
            point.co = (.29*cos(b),.29*sin(b),k/144,1)
        spring = bpy.data.objects.new("Resorte",curve)
        bpy.context.collection.objects.link(spring)
        spring.color = (*BLUE,1)
        cap = cylinder("Retenedor",.105,.39,0,.11,SILVER)
        cylinder("Centro de retencion",.05,.17,.11,.19,GOLD,cap)
        for obj in (spring,cap):
            obj.parent = hub
            obj.location.xy = x,y
        springs.append((spring,cap))
    return basket,hub,plates,lid,springs,ribs


def ramp(t,start,end):
    return smooth(max(0,min(1,(t-start)/(end-start))))


# Chapter, camera distance, elevation, axial target. The lens follows each insertion.
KEYS = [(0,15,1,1),(2,10,.38,.6),(4,24,.18,1),(5,17,.3,-3.6),
        (6,11,.86,-4),(7,14,.44,-2),(8,11,.9,-1.9),(9,15,.55,-2),
        (10,13,.86,-2.4),(11,13,.28,-3.6),(12,14,1,-1.3),
        (13,13,.6,-2.6),(14,14,.18,-.2),(15,21,.14,.5),
        (17,15,.32,.75),(18,12,1.12,1.55),(19,10,.25,2.3),
        (20,14,.63,1.2),(21,12,.12,1.1),(22,9,.11,.65),
        (23,13,-.52,-.3),(24,14,.2,.8),(25,10,.08,.67),
        (26,13,-.36,.15),(27,16,.8,.5),(28,20,.16,.42),
        (29,13,.32,.9),(30,16,1.08,.55)]


def pose(parts,cam,t):
    basket,hub,plates,lid,springs,ribs = parts
    # Explode, rebuild and replay. Axial clearances exaggerated for visibility.
    spread = ramp(t,2,3.8)-ramp(t,14,16.9)+.69*(ramp(t,27,28)-ramp(t,28,29))
    release = ramp(t,.1,.9)-ramp(t,1.6,2)+ramp(t,20,21)-ramp(t,23.5,25.6)
    release += ramp(t,29,29.75)
    basket.location.z = -4*spread
    hub.location.z = basket.location.z + 1.97*spread*(1-ramp(t,7.3,8.7)+ramp(t,27,28))
    hub.location.z += 8*(ramp(t,4,5)-ramp(t,6.2,7.3))
    # Integrate the relative speed so there is no phase jump at lockup.
    def integral(a,b):
        x = max(0,min(1,(t-a)/(b-a)))
        return (b-a)*(x**3-.5*x**4)+max(0,t-b)
    basket.rotation_euler.z = angle = t*1.48
    hub.rotation_euler.z = driven = angle-1.48*(
        integral(0,.7)-integral(1.5,2)+integral(20,21)-integral(23.5,25.6)+integral(29,29.75))
    lift = 12*ramp(t,4,5)
    for i,obj in enumerate(plates):
        start = [9.6,12.4,14,14.35,14.7,15.05,15.4][i]
        free = 1-ramp(t,start,start+1.05)+ramp(t,27,28)
        obj.location.z = basket.location.z + i*(.18+.054*release) + spread*(3.55+.30*i)*free
        obj.location.z += lift*(1-ramp(t,[8.5,11,13,13.5,14,14.5,15][i],start))
        obj.rotation_euler.z = driven if i%2 else angle
    lid.location.z = 1.26+.38*release+7.8*spread*(1-ramp(t,16,17.45)+ramp(t,27,28))
    lid.location.z += lift*(1-ramp(t,15.5,16.4))
    lid.rotation_euler.z = driven
    for j,(spring,cap) in enumerate(springs):
        spring.location.z = lid.location.z+.31-hub.location.z+spread*(.95-.7*ramp(t,18,19))+lift*(1-ramp(t,17,18.6))
        spring.scale.z = 1.11-.38*release+.34*spread
        cap.location.z = spring.location.z+spring.scale.z
    for a,b in zip(KEYS,KEYS[1:]):
        if t <= b[0]:
            d,e,z = [x+(y-x)*ramp(t,a[0],b[0]) for x,y in zip(a[1:],b[1:])]
            break
    az = -.5+.49*t
    # Open a virtual viewing window through the near wall while explaining slip.
    window = ramp(t,20.5,21)-ramp(t,25.6,26.2)
    for j,rib in enumerate(ribs):
        facing = cos(angle+j*tau/12+.33-az+pi/2)
        h = 1-.995*window*ramp(facing,.1,.55)
        rib.scale.z = h
        rib.location.z = -.32*(1-h)
    focus = Vector((0,0,z))
    cam.location = focus+Vector((sin(az)*cos(e),-cos(az)*cos(e),sin(e)))*d
    cam.rotation_euler = (focus-cam.location).to_track_quat("-Z","Y").to_euler()


def render(folder,width,counts):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x,scene.render.resolution_y = width,width*16//9
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 95
    scene.display.render_aa = "FXAA"
    shade = scene.display.shading
    shade.color_type = "OBJECT"
    shade.light = "MATCAP"
    shade.studio_light = "metal_shiny.exr"
    scene.world = bpy.data.worlds.new("Estudio")
    scene.world.color = (.005,.013,.03)
    shade.background_type = "WORLD"
    scene.view_settings.view_transform = "Standard"
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.lens = 48
    parts = build()
    index = 0
    for k,count in enumerate(counts):
        for i in range(count):
            pose(parts,cam,k+i/count)
            scene.render.filepath = str(folder/f"{index:05}.jpg")
            bpy.ops.render.render(write_still=True)
            index += 1


if __name__ == "__main__":
    dest,w,*lengths = sys.argv[sys.argv.index("--")+1:]
    render(Path(dest),int(w),list(map(int,lengths)))
