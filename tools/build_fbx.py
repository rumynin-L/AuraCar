#!/usr/bin/env python3
# Build a UE3-ready FBX (single-bone SkeletalMesh source) from the FreeCAD OBJ.
# Run with: blender -b -P tools/build_fbx.py -- [options]
#   --input FILE       OBJ from FreeCAD (default build/assembly_raw.obj)
#   --output FILE      FBX to write (default build/AssemblyPET.fbx)
#   --length UU        target car length in Unreal units (default 118 = Octane)
#   --ground UU        z of the ground plane relative to mesh origin (default -17)
#   --color HEX        base color of the whole car (default 323232)
#   --max-tris N       decimate to at most N triangles (default 40000)
#   --rot DEG          extra rotation about Z after the default 180 (default 0)
import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

# ---- args (after "--") ------------------------------------------------------
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = argparse.ArgumentParser()
p.add_argument("--input", default=os.path.join(ROOT, "build", "assembly_raw.obj"))
p.add_argument("--output", default=os.path.join(ROOT, "build", "AssemblyPET.fbx"))
p.add_argument("--length", type=float, default=118.0)
p.add_argument("--ground", type=float, default=-17.0)
p.add_argument("--color", default="323232")
p.add_argument("--max-tris", type=int, default=40000)
p.add_argument("--rot", type=float, default=0.0)
p.add_argument("--preview-dir", default=os.path.join(ROOT, "build", "preview"))
args = p.parse_args(argv)

# ---- fresh scene ------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---- import OBJ -------------------------------------------------------------
bpy.ops.wm.obj_import(filepath=args.input, forward_axis="Y", up_axis="Z")
obj = bpy.context.active_object
obj.name = "CarMesh"
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# ---- orient: FreeCAD +Y is the car front; Blender/UE convention is -Y ------
obj.rotation_euler = (0, 0, math.radians(180.0 + args.rot))
bpy.ops.object.transform_apply(rotation=True)

# ---- scale to target length, center X/Y, drop wheels onto the ground --------
xs = [v.co.x for v in obj.data.vertices]
ys = [v.co.y for v in obj.data.vertices]
zs = [v.co.z for v in obj.data.vertices]
xmin, xmax = min(xs), max(xs)
ymin, ymax = min(ys), max(ys)
zmin, zmax = min(zs), max(zs)
raw_len = ymax - ymin
s = args.length / raw_len
print(f"raw bbox: X {xmin:.1f}..{xmax:.1f}  Y {ymin:.1f}..{ymax:.1f}  Z {zmin:.1f}..{zmax:.1f}")
print(f"scale factor: {s:.5f} (raw length {raw_len:.1f} -> {args.length} uu)")

for v in obj.data.vertices:
    v.co.x = (v.co.x - (xmin + xmax) / 2) * s
    v.co.y = (v.co.y - (ymin + ymax) / 2) * s
    v.co.z = (v.co.z - zmin) * s + args.ground
obj.data.update()

# ---- cleanup ----------------------------------------------------------------
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.remove_doubles(threshold=0.0001 * s)
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode="OBJECT")

tris = sum(len(pg.vertices) - 2 for pg in obj.data.polygons)
if tris > args.max_tris:
    mod = obj.modifiers.new("dec", "DECIMATE")
    mod.ratio = args.max_tris / tris
    bpy.ops.object.modifier_apply(modifier=mod.name)
    print(f"decimated {tris} -> {sum(len(pg.vertices) - 2 for pg in obj.data.polygons)} tris")

bpy.ops.object.shade_auto_smooth(angle=math.radians(40))

# ---- UVs (model is a flat color, but materials want them) --------------------
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
bpy.ops.object.mode_set(mode="OBJECT")

# ---- material: dark grey, not quite black (as a small texture for easy UDK import)
c = int(args.color, 16)
srgb = [(c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255]
lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in srgb]
tex_path = os.path.join(os.path.dirname(os.path.abspath(args.output)), "CarPaint.png")
img = bpy.data.images.new("CarPaintTex", 8, 8)
img.pixels = [v for px in range(64) for v in (*lin, 1.0)]
img.filepath_raw = tex_path
img.file_format = "PNG"
img.save()

mat = bpy.data.materials.new("CarPaint")
mat.use_nodes = True
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()
out = nodes.new("ShaderNodeOutputMaterial")
out.location = (150, 0)
# Plain Diffuse BSDF only: PBR nodes (metallic/roughness) make UDK's FBX importer
# generate a material that fails to compile for SM3.
diff = nodes.new("ShaderNodeBsdfDiffuse")
diff.location = (-100, 0)
tex = nodes.new("ShaderNodeTexImage")
tex.image = img
tex.location = (-350, 0)
links.new(tex.outputs["Color"], diff.inputs["Color"])
links.new(diff.outputs["BSDF"], out.inputs["Surface"])
# UDK's FBX importer builds the material from the FBX *diffuse color* (which the
# Blender exporter takes from the viewport display color), not from the texture.
mat.diffuse_color = (*lin, 1.0)
obj.data.materials.append(mat)
print(f"material CarPaint #{args.color} (texture {tex_path})")

# ---- single-bone armature (fully static model) + standard car wheel bones ----
# Real RL car skeletons have wheel joints the game looks up (suspension/wheel
# attachments). Missing/odd bones poison the car's physics state (freeze + float).
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
arm = bpy.context.active_object
arm.name = "Root"
arm.scale = (1, 1, 1)
arm.rotation_euler = (0, 0, 0)
arm.location = (0, 0, 0)

# wheel centers in FreeCAD mm coords (from AssemblyPET placements), transformed
# exactly like the vertices: rotate 180 about Z, center X/Y, scale s, ground z
wheels_mm = {
    "FL_Disc_jnt": (-37.4, 168.5, 8.3),
    "FR_Disc_jnt": (22.6, 168.5, 8.3),
    "BL_Disc_jnt": (-37.4, 25.0, 8.3),
    "BR_Disc_jnt": (22.6, 25.0, 8.3),
}


def xform(px, py, pz):
    """Same transform as the vertices: rot 180 about Z, center X/Y, scale, ground."""
    x, y = -px, -py
    return (
        (x - (xmin + xmax) / 2) * s,
        (y - (ymin + ymax) / 2) * s,
        (pz - zmin) * s + args.ground,
    )


eb = arm.data.edit_bones
root = eb[0]
root.name = "root"
root.head = Vector((0, 0, 0))
root.tail = Vector((0, 0, 0.1))
for name, (px, py, pz) in wheels_mm.items():
    hx, hy, hz = xform(px, py, pz)
    b = eb.new(name)
    b.head = Vector((hx, hy, hz))
    b.tail = Vector((hx, hy, hz + 0.05))
    b.parent = root
bpy.ops.object.mode_set(mode="OBJECT")

vg = obj.vertex_groups.new(name="root")
vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
obj.parent = arm
mod = obj.modifiers.new("Armature", "ARMATURE")
mod.object = arm

# ---- export FBX (UE recipe: -Y forward, Z up, raw coordinates) --------------
bpy.ops.object.select_all(action="DESELECT")
obj.select_set(True)
arm.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.export_scene.fbx(
    filepath=args.output,
    use_selection=True,
    object_types={"MESH", "ARMATURE"},
    use_mesh_modifiers=True,
    mesh_smooth_type="OFF",
    use_armature_deform_only=True,
    add_leaf_bones=False,
    bake_anim=False,
    apply_unit_scale=False,
    apply_scale_options="FBX_SCALE_NONE",
    axis_forward="-Z",
    axis_up="Y",
    path_mode="COPY",
)
print(f"wrote {args.output}")

# ---- preview renders --------------------------------------------------------
os.makedirs(args.preview_dir, exist_ok=True)
world = bpy.data.worlds.new("W")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.75, 0.78, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
scene.world = world

sun_data = bpy.data.lights.new("Sun", "SUN")
sun_data.energy = 3.0
sun = bpy.data.objects.new("Sun", sun_data)
sun.rotation_euler = (math.radians(50), 0, math.radians(30))
scene.collection.objects.link(sun)

cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

bpy.context.view_layer.update()
center = Vector((0, 0, 0))
size = args.length


def look_at(cam_obj, target, dist, yaw_deg, pitch_deg):
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cam_obj.location = target + Vector((
        dist * math.cos(pitch) * math.sin(yaw),
        -dist * math.cos(pitch) * math.cos(yaw),
        dist * math.sin(pitch),
    ))
    direction = target - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


scene.render.engine = "CYCLES"
scene.cycles.samples = 24
scene.render.resolution_x = 640
scene.render.resolution_y = 480
scene.render.image_settings.file_format = "PNG"

views = [("front34", 35, 20), ("side", 90, 10), ("top", 0, 80), ("rear34", 215, 20)]
for name, yaw, pitch in views:
    look_at(cam, center + Vector((0, 0, 5)), size * 1.9, yaw, pitch)
    scene.render.filepath = os.path.join(args.preview_dir, f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", scene.render.filepath)
