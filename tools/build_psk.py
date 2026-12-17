#!/usr/bin/env python3
"""
Build build/AssemblyPET.psk directly in Unreal Engine 3 ActorX (.psk) format:
- Uses the exact 36-bone reference skeleton (REFSKELT) from Rocket League's
  Body_Octane_PremiumSkin_SK.psk so the game's vehicle physics, wheel raycasts,
  and AnimTree SkelControls all find every bone they expect.
- Decimates and cleans the FreeCAD mesh in Blender, orients the car along +X
  (forward = +X, right = +Y, up = +Z, matching Octane), scales length to 118 uu,
  and places the bottom of the wheels at Z = -21.0 uu (Octane ground level).
- Weights 100% of the visible car mesh rigidly to bone 1 (chassis_jnt), plus
  tiny degenerate zero-area triangles at each bone head weighted to bones 0..35
  so UDK never strips any bone from the skeleton on import.
"""
import math
import os
import struct
import sys

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Reference skeleton extracted from the game with umodel (see README). This file
# is NOT part of the repo; you must extract it yourself from your own game files.
OCTANE_PSK = os.environ.get("OCTANE_PSK", os.path.join(
    ROOT, "build", "octane_ref", "Body_Octane_SF", "SkeletalMesh3",
    "Body_Octane_PremiumSkin_SK.psk"))
RAW_OBJ = os.path.join(ROOT, "build", "assembly_raw.obj")
OUT_PSK = os.path.join(ROOT, "build", "AssemblyPET.psk")
TARGET_LENGTH = 118.0
GROUND_Z = -21.0
MAX_TRIS = 26000  # keeps wedge count well below uint16 limit (65535)

# 1. Read Octane's exact REFSKELT section
oct_bytes = open(OCTANE_PSK, "rb").read()
pos = 0
refskelt_chunk = None
bone_Count = 0
while pos < len(oct_bytes):
    tag, flags, size, count = struct.unpack_from("<20s3i", oct_bytes, pos)
    tag_s = tag.split(b"\x00", 1)[0].decode("ascii", "replace")
    pos += 32
    chunk = oct_bytes[pos : pos + size * count]
    pos += size * count
    if tag_s == "REFSKELT":
        refskelt_chunk = chunk
        bone_Count = count
        break

assert refskelt_chunk is not None and bone_Count == 36, "Failed to read Octane REFSKELT"

# Extract bone names and local positions
bone_names = []
for i in range(bone_Count):
    b = refskelt_chunk[i * 120 : (i + 1) * 120]
    name = b[:64].split(b"\x00", 1)[0].decode("ascii", "replace")
    bone_names.append(name)
print(f"Loaded {bone_Count} bones from Octane: {bone_names[:5]} ...")

# 2. Load and process mesh in Blender
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=RAW_OBJ, forward_axis="Y", up_axis="Z")
obj = bpy.context.active_object
obj.name = "CarMesh"
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# In FreeCAD OBJ:
#   +Y is car front (0..191), X is left-right (-49..+49), Z is up (-15..+33).
# In Octane PSK coordinates:
#   +X is car front, +Y is car right, +Z is car up.
# Mapping (FreeCAD -> Octane PSK):
#   X_psk = +Y_fc
#   Y_psk = +X_fc
#   Z_psk = +Z_fc
# (Check handedness: det([0,1,0; 1,0,0; 0,0,1]) = -1, which flips winding if done
#  directly; instead rotate -90 deg around Z: X_psk = +Y_fc, Y_psk = -X_fc, Z_psk = +Z_fc,
#  det = +1 so normals/winding stay outward!)
obj.rotation_euler = (0.0, 0.0, -math.pi / 2.0)
bpy.ops.object.transform_apply(rotation=True)

# Weld and clean before decimation
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.remove_doubles(threshold=0.01)
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode="OBJECT")

tris = sum(len(pg.vertices) - 2 for pg in obj.data.polygons)
if tris > MAX_TRIS:
    mod = obj.modifiers.new("dec", "DECIMATE")
    mod.ratio = MAX_TRIS / tris
    bpy.ops.object.modifier_apply(modifier=mod.name)

# Triangulate all polygons so every polygon is a triangle
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.quads_convert_to_tris()
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
bpy.ops.object.mode_set(mode="OBJECT")

me = obj.data
xs = np.array([v.co.x for v in me.vertices], dtype=np.float32)
ys = np.array([v.co.y for v in me.vertices], dtype=np.float32)
zs = np.array([v.co.z for v in me.vertices], dtype=np.float32)

xmin, xmax = float(xs.min()), float(xs.max())
ymin, ymax = float(ys.min()), float(ys.max())
zmin, zmax = float(zs.min()), float(zs.max())

scale = TARGET_LENGTH / (xmax - xmin)
# Center X slightly forward like Octane (center at +8 uu) or at 0; center Y at 0;
# put wheel bottoms at GROUND_Z (-21.0 uu).
xs = (xs - (xmin + xmax) * 0.5) * scale + 8.0
ys = (ys - (ymin + ymax) * 0.5) * scale
zs = (zs - zmin) * scale + GROUND_Z

pts = np.stack([xs, ys, zs], axis=1).astype("<f4")
n_real_pts = len(pts)

# Add 36 tiny degenerate points at (0, 0, 0) so every bone 0..35 has at least
# one weighted vertex and UDK keeps all 36 bones active.
dummy_pts = np.zeros((36, 3), dtype="<f4")
all_pts = np.vstack([pts, dummy_pts])

print(f"Mesh points: {n_real_pts} (+36 dummy = {len(all_pts)})")
print(f"BBox in PSK: X [{xs.min():.2f}, {xs.max():.2f}]  Y [{ys.min():.2f}, {ys.max():.2f}]  Z [{zs.min():.2f}, {zs.max():.2f}]")

# Build wedges (VTXW0000) and faces (FACE0000)
# Note: UE3 PSK imported into UDK flips Y handedness on faces if winding isn't standard PSK.
# Let's check winding from Body_Octane_PremiumSkin_SK.psk or preserve standard Blender->PSK.
uv_layer = me.uv_layers.active.data
wedges = []
wedge_map = {}
faces = []

for poly in me.polygons:
    assert len(poly.vertices) == 3
    w_idx = []
    for loop_i, vert_i in zip(poly.loop_indices, poly.vertices):
        uv = uv_layer[loop_i].uv
        key = ( int(vert_i), round(float(uv[0]), 4), round(1.0 - float(uv[1]), 4), 0 )
        wi = wedge_map.get(key)
        if wi is None:
            wi = len(wedges)
            wedge_map[key] = wi
            wedges.append((int(vert_i), float(uv[0]), float(1.0 - uv[1]), 0))
        w_idx.append(wi)
    # Note: in PSK, face wedge order (w0, w2, w1) vs (w0, w1, w2) determines normal direction
    faces.append((w_idx[0], w_idx[2], w_idx[1], 0, 0, 1))

# Add 12 degenerate triangles using the 36 dummy points (3 per triangle),
# First triangle on material 1 so UDK keeps both Material[0] (Chassis) and Material[1] (Skin)
for t in range(12):
    p0 = n_real_pts + t * 3
    p1 = n_real_pts + t * 3 + 1
    p2 = n_real_pts + t * 3 + 2
    mat_idx = 1 if t == 0 else 0
    w0 = len(wedges); wedges.append((p0, 0.0, 0.0, mat_idx))
    w1 = len(wedges); wedges.append((p1, 0.0, 0.0, mat_idx))
    w2 = len(wedges); wedges.append((p2, 0.0, 0.0, mat_idx))
    faces.append((w0, w1, w2, mat_idx, 0, 1))

print(f"Wedges: {len(wedges)} (limit 65535), Faces: {len(faces)}")
assert len(wedges) < 65535, f"Too many wedges: {len(wedges)}"

# Pack sections
def make_header(tag: str, flags: int, size: int, count: int) -> bytes:
    return struct.pack("<20s3i", tag.encode("ascii"), flags, size, count)

out = bytearray()

# ACTRHEAD
out += make_header("ACTRHEAD", 0x1E83B9, 0, 0)

# PNTS0000 (12 bytes per point)
out += make_header("PNTS0000", 0x1E83B9, 12, len(all_pts))
out += all_pts.tobytes()

# VTXW0000 (16 bytes per wedge)
dt_vw = np.dtype([("point", "<H"), ("pad", "<H"), ("u", "<f4"), ("v", "<f4"), ("mat", "B"), ("res", "B"), ("pad2", "<H")])
vw_arr = np.zeros(len(wedges), dtype=dt_vw)
for i, (pt, u, v, m) in enumerate(wedges):
    vw_arr[i] = (pt, 0, u, v, m, 0, 0)
out += make_header("VTXW0000", 0x1E83B9, 16, len(vw_arr))
out += vw_arr.tobytes()

# FACE0000 (12 bytes per face)
dt_fc = np.dtype([("w0", "<H"), ("w1", "<H"), ("w2", "<H"), ("mat", "B"), ("aux", "B"), ("smooth", "<I")])
fc_arr = np.zeros(len(faces), dtype=dt_fc)
for i, f in enumerate(faces):
    fc_arr[i] = f
out += make_header("FACE0000", 0x1E83B9, 12, len(fc_arr))
out += fc_arr.tobytes()

# MATT0000 (88 bytes per material: 2 materials: CarPaint and CarSkin)
out += make_header("MATT0000", 0x1E83B9, 88, 2)
out += struct.pack("<64s6i", b"CarPaint", 0, 0, 0, 0, 0, 0)
out += struct.pack("<64s6i", b"CarSkin", 1, 0, 0, 0, 0, 0)

# REFSKELT (exact 36 bones from Octane)
out += make_header("REFSKELT", 0x1E83B9, 120, bone_Count)
out += refskelt_chunk

# RAWWEIGHTS (12 bytes per weight: float weight, int32 point, int32 bone)
# All real vertices -> bone 1 (chassis_jnt)
# Dummy vertex k (k=0..35) -> bone k
dt_rw = np.dtype([("weight", "<f4"), ("point", "<i4"), ("bone", "<i4")])
rw_arr = np.zeros(len(all_pts), dtype=dt_rw)
for i in range(n_real_pts):
    rw_arr[i] = (1.0, i, 1)  # bone 1 = chassis_jnt
for b in range(36):
    rw_arr[n_real_pts + b] = (1.0, n_real_pts + b, b)
out += make_header("RAWWEIGHTS", 0x1E83B9, 12, len(rw_arr))
out += rw_arr.tobytes()

open(OUT_PSK, "wb").write(out)
print(f"Wrote {OUT_PSK} ({len(out)} bytes)")
