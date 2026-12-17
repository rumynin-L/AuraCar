#!/usr/bin/env python3
# Validate the exported FBX: reimport and print structure.
# Run with: blender -b -P tools/check_fbx.py -- [fbx]
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fbx = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(ROOT, "build", "AssemblyPET.fbx")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)

for obj in bpy.context.scene.objects:
    print(f"object: {obj.name} type={obj.type}")
    if obj.type == "MESH":
        me = obj.data
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        print(f"  tris={sum(len(p.vertices) - 2 for p in me.polygons)} verts={len(me.vertices)}")
        print(f"  bbox X {min(xs):.1f}..{max(xs):.1f}  Y {min(ys):.1f}..{max(ys):.1f}  Z {min(zs):.1f}..{max(zs):.1f}")
        print(f"  materials: {[m.name for m in me.materials]}")
        print(f"  vertex groups: {[g.name for g in obj.vertex_groups]}")
        print(f"  armature modifier: {[m.object.name if m.object else None for m in obj.modifiers if m.type == 'ARMATURE']}")
        print(f"  parent: {obj.parent.name if obj.parent else None}")
    if obj.type == "ARMATURE":
        for b in obj.data.bones:
            print(f"  bone: {b.name} head={tuple(round(x,1) for x in b.head_local)} tail={tuple(round(x,1) for x in b.tail_local)}")
