#!/usr/bin/env python3
# Probe the FreeCAD document structure. Run with: freecadcmd tools/fcstd_probe.py
import FreeCAD as App
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FCSTD = os.environ.get("FCSTD_IN", os.path.join(ROOT, "AssemblyPET.FCStd"))
doc = App.openDocument(FCSTD)
print("FreeCAD version:", App.Version())
print("Objects:", len(doc.Objects))
for obj in doc.Objects:
    has_shape = hasattr(obj, "Shape") and not obj.Shape.isNull() if hasattr(obj, "Shape") else False
    line = f"{obj.Name:35s} {obj.TypeId:30s} shape={has_shape}"
    if has_shape:
        bb = obj.Shape.BoundBox
        line += f" bbox=({bb.XLength:.1f} x {bb.YLength:.1f} x {bb.ZLength:.1f})"
        try:
            line += f" vol={obj.Shape.Volume:.0f}"
        except Exception:
            pass
    if hasattr(obj, "Visibility"):
        line += f" visible={obj.Visibility}"
    print(line)

# global placements of shape objects
print("\n-- placements --")
for obj in doc.Objects:
    if hasattr(obj, "Shape") and not obj.Shape.isNull():
        try:
            gp = obj.getGlobalPlacement()
            print(f"{obj.Name:35s} global=({gp.Base.x:.1f},{gp.Base.y:.1f},{gp.Base.z:.1f})")
        except Exception as e:
            print(f"{obj.Name:35s} global=? ({e})")
