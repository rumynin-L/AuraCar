#!/usr/bin/env python3
# Inspect transforms of an FBX: run with blender -b -P tools/inspect_fbx.py -- [fbx]
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fbx = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(ROOT, "build", "AssemblyPET.fbx")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)

for obj in bpy.context.scene.objects:
    print(obj.name, obj.type,
          "world_scale:", tuple(round(v, 5) for v in obj.matrix_world.to_scale()),
          "world_loc:", tuple(round(v, 5) for v in obj.matrix_world.to_translation()),
          "world_rot:", tuple(round(v, 5) for v in obj.matrix_world.to_euler()))
    if obj.type == "ARMATURE":
        for b in obj.data.bones:
            print("  bone", b.name, "head", tuple(round(v, 5) for v in b.head_local),
                  "tail", tuple(round(v, 5) for v in b.tail_local),
                  "matrix_scale:", tuple(round(v, 5) for v in b.matrix.to_scale()))
        for pb in obj.pose.bones:
            print("  pose", pb.name,
                  "loc:", tuple(round(v, 5) for v in pb.location),
                  "scale:", tuple(round(v, 5) for v in pb.scale),
                  "quat:", tuple(round(v, 5) for v in pb.rotation_quaternion))
