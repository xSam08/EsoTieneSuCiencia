"""Blender proof of a multi-plate clutch, driven by three shot lengths."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.bearing_scene import ring


def wedge(parent, lo, hi, a, span, z, depth, color):
    points = [(r*math.cos(t),r*math.sin(t),h)
              for h in (z,z+depth)
              for r,t in ((lo,a),(hi,a),(hi,a+span),(lo,a+span))]
    mesh = bpy.data.meshes.new("Sector")
    mesh.from_pydata(points,[],[(3,2,1,0),(4,5,6,7)]+[
        (j,(j+1)%4,4+(j+1)%4,4+j) for j in range(4)])
    obj = bpy.data.objects.new("Sector", mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.color = (*color,1)
    bevel = obj.modifiers.new("Highlight","BEVEL")
    bevel.width = .012
    bevel.segments = 2
    return obj


def plate(i):
    friction = i%2 == 0
    color = (.04,.81,.72) if friction else (.94,.45,.085)
    lo,hi = (1.23,2.14) if friction else (1.12,2.07)
    obj = ring("Friction" if friction else "Steel",
               [(lo,-.07),(hi,-.07),(hi,.07),(lo,.07)],color)
    for j in range(12):
        a = math.tau*j/12
        wedge(obj,hi-.045 if friction else .94,hi+.19 if friction else lo+.045,
              a,.14,-.065,.13,color)
    if friction:
        for j in range(24):
            wedge(obj,1.32,2.05,j*math.tau/24,.232,.07,.035,(.09,.24,.25))
    return obj


def smooth(t):
    return t*t*(3-2*t)


def render(folder, lengths, engage=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = 1080,1920
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 8
    scene.display.render_aa = "FXAA"
    shading = scene.display.shading
    shading.light = "MATCAP"
    shading.studio_light = "metal_shiny.exr"
    shading.color_type = "OBJECT"
    scene.view_settings.view_transform = "Standard"
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.lens = 52
    stack = [plate(i) for i in range(7)]
    frame = 0
    for shot, count in enumerate(lengths):
        for n in range(count):
            p = n/count
            time = frame/30
            spread = math.sin(math.pi*p)**2 if shot == 1 else 0
            tilt = .88-.53*spread+.3*(smooth(p) if shot==2 else 0)
            distance = 12.6+2.5*spread-2.8*(1-smooth(p) if shot==0 else 0)
            if engage:
                spread = 1-smooth(min(1,max(0,(p-.16)/.56)))
                tilt = .27+.65*smooth(p)
                distance = 15.6-5.4*smooth(p)
            az = -.63+.45*time
            cam.location = Vector((math.sin(az)*math.cos(tilt),
                                   -math.cos(az)*math.cos(tilt),math.sin(tilt)))*distance
            cam.rotation_euler = (-cam.location).to_track_quat("-Z","Y").to_euler()
            for i,obj in enumerate(stack):
                obj.location.z = (i-3)*(.175+.70*spread)
                obj.rotation_euler.z = time*1.1 + (smooth(p)*math.tau/3
                                                    if shot==1 and i%2==0 else 0)
                if engage:
                    # Steel catches up as the friction plates clamp.
                    u = min(1,max(0,(p-.52)/.20))
                    driven = .1*u*u + max(0,p-.72)
                    obj.rotation_euler.z = count/30*1.8*(driven if i%2 else p)
            scene.render.filepath = str(folder/f"{frame:05}.png")
            bpy.ops.render.render(write_still=True)
            frame += 1


if __name__ == "__main__":
    folder, *counts = sys.argv[sys.argv.index("--")+1:]
    engage = counts[0] == "engage"
    render(Path(folder),list(map(int,counts[1:] if engage else counts)),engage)
