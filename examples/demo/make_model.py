# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Makes ``models/lamp.FCStd``, the model of the demonstration: a small signal lamp, invented for this purpose.

    <python of FreeCAD> examples/demo/make_model.py

The file is kept in git, so that the demonstration needs this program only when the lamp changes. Lengths in mm, z upwards, front towards -y.
"""
import sys

# Folder of the FreeCAD modules: application of macOS, then conda environment. A folder that does not exist is ignored.
sys.path += ["/Applications/FreeCAD.app/Contents/Resources/lib", sys.prefix + "/lib"]

# Must stay before the other imports: FreeCAD erases the names already defined in the script that loads it.
import FreeCAD  # noqa: E402,F401

import math  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402,F811
from pathlib import Path  # noqa: E402

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

V = App.Vector


def ring(outside, inside, height, z):
    """Tube around the z axis, from the height ``z``."""
    return Part.makeCylinder(outside, height, V(0, 0, z)).cut(Part.makeCylinder(inside, height, V(0, 0, z)))


def filament():
    """Wire of 1.2 mm wound in five turns of 9 mm in radius."""
    helix = Part.makeHelix(6, 30, 9)
    # The section of a sweep must stand on the start of its path, across its direction.
    section = Part.Wire(Part.makeCircle(0.6, V(9, 0, 0), V(0, 1, 6 / (2 * math.pi * 9))))
    coil = Part.Wire(helix.Edges).makePipeShell([section], True, True)
    coil.translate(V(0, 0, 32))
    return coil


def shapes():
    """The parts as ``{group: {name: shape}}``."""
    base = Part.makeCylinder(32, 18)
    # Edge number 0 of a cylinder is its upper circle.
    base = base.makeFillet(3, [base.Edges[0]])
    screws = {f"Screw_{i}": Part.makeCylinder(2.6, 2.5, V(26, 0, 18)).fuse(Part.makeCylinder(1.5, 8, V(26, 0, 10))) for i in range(4)}
    for i, screw in enumerate(screws.values()):
        screw.rotate(V(), V(0, 0, 1), 45 + 90 * i)
    holes = [Part.makeCylinder(1.5, 8, V(*(26 * f(math.radians(45 + 90 * i)) for f in (math.cos, math.sin)), 10)) for i in range(4)]
    # A flat face on the front receives the printed name.
    face = Part.makeBox(40, 6, 14, V(-20, -36, 2))
    return {"Body": {"Base": base.cut([*holes, face]), "Collar": ring(22, 19, 8, 18), **screws},
            "Light": {"Glass": ring(19, 17, 62, 20).fuse(Part.makeCylinder(19, 2, V(0, 0, 82))), "Holder": Part.makeCylinder(10, 11, V(0, 0, 18)),
                      "Filament": filament(), "Cap": ring(21, 19, 6, 78)}}


def main():
    """Write the document, one group for each half of the lamp."""
    document = App.newDocument("lamp")
    for group, parts in shapes().items():
        folder = document.addObject("App::DocumentObjectGroup", group)
        for name, shape in parts.items():
            item = document.addObject("Part::Feature", name)
            item.Shape = shape
            folder.addObject(item)
    document.recompute()
    target = Path(__file__).resolve().parent / "models" / "lamp.FCStd"
    document.saveAs(str(target))
    print(target)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    # FreeCAD can crash when Python closes it: leave without it.
    os._exit(0)
