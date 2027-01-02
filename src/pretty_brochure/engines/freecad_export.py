# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Triangles of the parts of a FreeCAD document. Run by the Python of FreeCAD:

    <python of FreeCAD> freecad_export.py <job.json>

The job gives ``file``, ``tolerance`` in mm, ``target`` without suffix, and for a section ``cut``, ``show`` and ``hide``, see ``project.py``.
Writes ``<target>.json``, the parts with their names, and ``<target>.npz``, their triangles in mm at their place in the assembly.
The document is read as it was saved: nothing is calculated again, so no expression nor macro of the document runs.
"""
import sys

# Folder of the FreeCAD modules: application of macOS, then conda environment. A folder that does not exist is ignored.
sys.path += ["/Applications/FreeCAD.app/Contents/Resources/lib", sys.prefix + "/lib"]

# Must stay before the other imports: FreeCAD erases the names already defined in the script that loads it.
import FreeCAD  # noqa: E402,F401

import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402,F811

import FreeCAD as App  # noqa: E402
import numpy as np  # noqa: E402
import Part  # noqa: E402
from naming import matches  # noqa: E402  (found because this script is in the same folder)

# Kinds that hold other objects. A body also holds objects, but they are the steps of its construction: it is one part.
GROUPS = ("App::DocumentObjectGroup", "App::Part", "Assembly::AssemblyObject")


def parts(document):
    """Every visible part as ``(names, shape)``, at its place in the assembly.

    ``names``: the internal name, the label, those of the original when the part is a link, and the path "Group/Part".
    An object without solid nor face, such as a sketch, is left out, and so is what is hidden, with everything inside it.
    """
    found = []

    def visit(root, path, item, trail):
        """Look at ``item``, reached from ``root`` by the names of ``path``. FreeCAD needs this way to know its place."""
        source = item.getLinkedObject(True)
        names = [item.Name, item.Label, source.Name, source.Label]
        if not getattr(item, "Visibility", True):
            return
        if source.isDerivedFrom(GROUPS[0]) or source.TypeId in GROUPS:
            for sub in item.getSubObjects():
                child = item.getSubObject(sub, retType=1)
                if child is not None:
                    visit(root, path + sub, child, [*trail, item.Label])
            return
        # Planes, axes and joints of an assembly have no shape, or an endless one.
        shape = Part.getShape(root, path, needSubElement=False)
        if shape.isNull() or not shape.Faces or source.TypeId in ("App::Plane", "App::Line", "PartDesign::Plane"):
            return
        found.append((list(dict.fromkeys([*names, "/".join([*trail, item.Label])])), shape))

    # `RootObjects`: what is inside no other object. An object used by a group or by an operation is reached through it, or not wanted.
    for item in document.RootObjects:
        visit(item, "", item, [])
    return found


def triangles(shape, tolerance):
    """Corners and directions ``(n, 3, 3)`` of the triangles. ``tolerance``: largest distance to the true surface, in mm.

    The directions are averaged inside each face only: a cylinder looks round and its edges stay sharp.
    """
    corners, normals = [np.zeros((0, 3, 3))], [np.zeros((0, 3, 3))]
    # The whole shape first: two faces that touch then share the points of their common edge, without a slit between them.
    shape.tessellate(tolerance)
    for face in shape.Faces:
        points, trio = face.tessellate(tolerance)
        if not trio:
            continue
        p, t = np.array([tuple(q) for q in points]), np.array(trio)
        # Its length is twice the area of the triangle: in the mean, a large triangle counts more than a sliver.
        flat = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        total = np.zeros_like(p)
        for k in range(3):
            np.add.at(total, t[:, k], flat)
        total /= np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-20)
        corners.append(p[t])
        normals.append(total[t])
    return np.concatenate(corners), np.concatenate(normals)


def main(job):
    """Export one document, cut or not. Fails when nothing is visible: an empty picture would be made without a word."""
    document = App.openDocument(job["file"], True)
    found = parts(document)
    if not found:
        raise SystemExit("no visible part in this document")
    names, arrays = [], {}
    for name, shape in found:
        if job.get("cut"):
            # Only what the scene shows is cut: a section of hundreds of hidden parts would take minutes.
            if not matches(name, job["show"]) or matches(name, job["hide"]):
                continue
            if not matches(name, job["cut"]["except"]):
                low, high = job["cut"]["box"]
                shape = shape.cut(Part.makeBox(*(b - a for a, b in zip(low, high)), App.Vector(*low)))
        corners, normals = triangles(shape, job["tolerance"])
        # A part that was entirely in the box has nothing left.
        if len(corners):
            arrays[f"p{len(names)}"], arrays[f"n{len(names)}"] = corners.astype("f4"), normals.astype("f4")
            names.append(name)
    np.savez(job["target"] + ".npz", **arrays)
    with open(job["target"] + ".json", "w", encoding="utf-8") as file:
        # "count" is the number of parts of the model, whatever this section shows.
        json.dump({"parts": names, "count": len(found)}, file)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as source:
        main(json.load(source))
    sys.stdout.flush()
    # FreeCAD can crash when Python closes it: leave without it.
    os._exit(0)
