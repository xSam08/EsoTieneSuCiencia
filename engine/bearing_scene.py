"""Blender-only geometry and animation for the bearing study."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.bearing import pose, BALLS, PITCH, RADIUS, FRAMES


def ring(name, profile, color):
    vertices, faces = [], []
    steps = 128
    n = len(profile)
    for i in range(steps):
        a = i*math.tau/steps
        for j,(r,z) in enumerate(profile):
            vertices.append((r*math.cos(a),r*math.sin(a),z))
            k = (i+1)%steps
            h = (j+1)%n
            faces.append((i*n+j,k*n+j,k*n+h,i*n+h))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    obj.color = (*color,1)
    for poly in mesh.polygons:
        poly.use_smooth = True
    bevel = obj.modifiers.new("Edge highlights","BEVEL")
    bevel.width = .025
    bevel.segments = 3
    obj.modifiers.new("Surface normals","WEIGHTED_NORMAL")
    return obj


def build(path):
    collection = bpy.data.collections.new("Bearing")
    bpy.context.scene.collection.children.link(collection)
    cyan = (.035,.77,.71)
    steel = (.62,.76,.9)
    gold = (1,.43,.055)
    # Radial section, revolved around the shaft. Grooves clear the balls.
    curve = [(math.sqrt(RADIUS**2-(i*.03)**2),i*.03) for i in range(-7,8)]
    ring("Outer",[(1.9,-.49),(2.35,-.49),(2.35,.49),(1.9,.49)]
         + [(PITCH+r,z) for r,z in reversed(curve)],steel)
    ring("Inner",[(.69,-.49),(1.3,-.49)]+[(PITCH-r,z) for r,z in curve]
         +[(1.3,.49),(.69,.49)],cyan)
    for name,r,color in (("OuterTrim",2.18,cyan),("InnerTrim",.89,steel)):
        ring(name,[(r,.49),(r+.055,.49),(r+.055,.505),(r,.505)],color)
    bpy.ops.mesh.primitive_cylinder_add(vertices=36,radius=.098,depth=.018,location=(1.12,0,.495))
    marker = bpy.context.object
    marker.name = "InnerMark"
    marker.color = (.012,.03,.05,1)
    bpy.ops.object.transform_apply(location=True,rotation=False,scale=False)
    for side in (-1,1):
        z = side*.395
        ring("Cage"+str(side),[(1.49,z-.035),(1.71,z-.035),
                              (1.71,z+.035),(1.49,z+.035)],gold)
    for i in range(BALLS):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,radius=RADIUS)
        ball = bpy.context.object
        ball.name = "Ball"+str(i)
        ball.color = (*steel,1)
        for poly in ball.data.polygons:
            poly.use_smooth = True
        bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.082,depth=.9)
        pin = bpy.context.object
        pin.name = "Pin"+str(i)
        pin.color = (*gold,1)
    for obj in list(bpy.context.scene.objects):
        collection.objects.link(obj)
    bpy.data.libraries.write(str(path), {collection})


def load(path):
    with bpy.data.libraries.load(str(path),link=False) as (src,dst):
        if "Bearing" not in src.collections:
            raise ValueError("Missing Bearing collection")
        dst.collections = ["Bearing"]
    group = dst.collections[0]
    bpy.context.scene.collection.children.link(group)
    return group


def render(path, folder, width):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = width,width*16//9
    scene.render.resolution_percentage = 100
    scene.render.fps = 30
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 8
    scene.display.render_aa = 'FXAA'
    shading = scene.display.shading
    shading.light = "MATCAP"
    shading.studio_light = "metal_shiny.exr"
    shading.color_type = "OBJECT"
    shading.show_specular_highlight = True
    scene.view_settings.view_transform = 'Standard'
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.lens = 52
    groups = [load(path),load(path)]
    for f in range(FRAMES):
        shot, orbit, elevation, distance, gap, spin, travel = pose(f)
        for i,group in enumerate(groups):
            group.hide_render = i != shot
        for obj in groups[shot].objects:
            name = obj.name.split(".")[0]
            if name.startswith("Inner"):
                obj.location.z = gap
                obj.rotation_euler.z = spin
            elif name.startswith("Outer"):
                obj.location.z = -gap
            elif name.startswith(("Ball","Pin")):
                ball = name.startswith("Ball")
                angle = travel+math.tau*(int(name[4 if ball else 3:])+(0 if ball else .5))/BALLS
                obj.location = (PITCH*math.cos(angle),PITCH*math.sin(angle),0)
                if ball:
                    obj.rotation_euler.z = travel*(1-PITCH/RADIUS)
        cam.location = Vector((math.sin(orbit)*math.cos(elevation),
                               -math.cos(orbit)*math.cos(elevation),math.sin(elevation)))*distance
        cam.rotation_euler = (-cam.location).to_track_quat("-Z","Y").to_euler()
        scene.render.filepath = str(folder/f"{f:04}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mode, file, *args = sys.argv[sys.argv.index("--")+1:]
    if mode == "build":
        build(Path(file))
    else:
        render(Path(file),Path(args[0]),int(args[1]))
