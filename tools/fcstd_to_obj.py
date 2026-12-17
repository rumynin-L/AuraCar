#!/usr/bin/env python3
# Tessellate the FreeCAD assembly and export a single merged OBJ (millimeters).
# Run with: freecadcmd tools/fcstd_to_obj.py [input.FCStd] [output.obj]
import os
import FreeCAD as App
import MeshPart
import Mesh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN_FCSTD = os.environ.get("FCSTD_IN", os.path.join(ROOT, "AssemblyPET.FCStd"))
OUT_OBJ = os.environ.get("OBJ_OUT", os.path.join(ROOT, "build", "assembly_raw.obj"))
LINEAR_DEFLECTION = 0.05   # mm
ANGULAR_DEFLECTION = 0.35  # rad

doc = App.openDocument(IN_FCSTD)

combined = Mesh.Mesh()
n_parts = 0
for obj in doc.Objects:
    if obj.TypeId != "Part::FeaturePython":
        continue
    if not hasattr(obj, "Shape") or obj.Shape.isNull():
        continue
    mesh = MeshPart.meshFromShape(
        Shape=obj.Shape,
        LinearDeflection=LINEAR_DEFLECTION,
        AngularDeflection=ANGULAR_DEFLECTION,
        Relative=False,
    )
    combined.addMesh(mesh)
    n_parts += 1
    print(f"tessellated {obj.Name}: {mesh.CountFacets} tris")

combined.write(OUT_OBJ)
bb = combined.BoundBox
print(f"\nparts: {n_parts}")
print(f"triangles: {combined.CountFacets}")
print(f"bbox mm: X {bb.XMin:.1f}..{bb.XMax:.1f}  Y {bb.YMin:.1f}..{bb.YMax:.1f}  Z {bb.ZMin:.1f}..{bb.ZMax:.1f}")
print(f"size mm: {bb.XLength:.1f} x {bb.YLength:.1f} x {bb.ZLength:.1f}")
print(f"wrote {OUT_OBJ}")
