# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Makes a GLB file with one object for each material, from one with thousands of objects.

KiCad writes each face of each component as an object of its own: an electronic board has tens of thousands of them, and Blender needs more
than ten minutes to open it. The picture only needs the triangles and their materials, so everything is joined, at its final place.

Used inside Blender, and by the tests with an ordinary Python: only NumPy is needed.
"""
import json
import struct

import numpy as np

# Below this number of objects, Blender is fast enough and the file is used as it is.
MANY = 200
# Numbers of the GLTF format: how a value is stored, and how many values make one item.
KINDS = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
POSITION, NORMAL, TRIANGLES = "POSITION", "NORMAL", 4


def read(path):
    """Description and data ``(dict, memoryview)`` of a GLB file. Raises ValueError when it is something else."""
    raw = memoryview(path.read_bytes())
    if bytes(raw[:4]) != b"glTF":
        raise ValueError(f"{path.name} is not a GLB file")
    size = struct.unpack_from("<I", raw, 12)[0]
    # After the description, 8 bytes give the length and the kind of the second block.
    return json.loads(bytes(raw[20:20 + size])), raw[28 + size:]


def simple(document):
    """True when joining loses nothing: triangles with a place and a direction, no picture, no movement, no compression."""
    if any(document.get(word) for word in ("images", "skins", "animations", "extensionsRequired")) or len(document.get("buffers", [])) != 1:
        return False
    return all(p.get("mode", TRIANGLES) == TRIANGLES and "indices" in p and set(p["attributes"]) == {POSITION, NORMAL} and not p.get("targets")
               for mesh in document.get("meshes", []) for p in mesh["primitives"]) and not any("sparse" in a for a in document.get("accessors", []))


def matrix(node):
    """Place of a node in its parent, as a 4 x 4 table. The format allows a table, or a move, a turn and a scale."""
    if "matrix" in node:
        # Written column after column in the file.
        return np.array(node["matrix"], dtype=float).reshape(4, 4).T
    # A turn is four numbers (a quaternion), with the real part last. The values by default mean "no turn".
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    result = np.eye(4)
    result[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    # The format wants a point to be scaled first, then turned, then moved: so the scale multiplies the columns.
    result[:3, :3] *= node.get("scale", (1, 1, 1))
    result[:3, 3] = node.get("translation", (0, 0, 0))
    return result


def items(document, data, number):
    """Values of an accessor, one item on each line."""
    accessor = document["accessors"][number]
    view = document["bufferViews"][accessor["bufferView"]]
    kind, width = np.dtype(KINDS[accessor["componentType"]]).newbyteorder("<"), WIDTHS[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    # A stride means that other values stand between two items.
    step = view.get("byteStride") or kind.itemsize * width
    return np.ndarray((accessor["count"], width), kind, data, start, (step, kind.itemsize))


def collect(document, data):
    """Triangles of the whole scene, at their final place, as ``{material: [(positions, normals, indices)]}``."""
    found = {}
    waiting = [(number, np.eye(4)) for number in document["scenes"][document.get("scene", 0)]["nodes"]]
    # A list and no recursion: the depth of the tree is chosen by the program that wrote the file.
    while waiting:
        number, above = waiting.pop()
        node = document["nodes"][number]
        place = above @ matrix(node)
        waiting += [(child, place) for child in node.get("children", [])]
        if "mesh" not in node:
            continue
        turn = place[:3, :3]
        # Directions follow the inverse of the table when a scale changes the proportions.
        upright = np.linalg.inv(turn).T
        for p in document["meshes"][node["mesh"]]["primitives"]:
            corners = items(document, data, p["attributes"][POSITION]) @ turn.T + place[:3, 3]
            normals = items(document, data, p["attributes"][NORMAL]) @ upright.T
            length = np.linalg.norm(normals, axis=1, keepdims=True)
            # A direction without length stays at zero, instead of a division by zero.
            normals = normals / np.where(length > 0, length, 1)
            faces = items(document, data, p["indices"]).reshape(-1, 3)
            # A mirror turns the triangles inside out: their order is reversed.
            faces = faces[:, ::-1] if np.linalg.det(turn) < 0 else faces
            found.setdefault(p.get("material"), []).append((corners.astype("<f4"), normals.astype("<f4"), faces.astype("<u4")))
    return found


def merge(source, target):
    """Write in ``target`` the file ``source`` with one object for each material.

    ``source``, ``target``: paths (pathlib). Returns False, and writes nothing, when the file has few objects or things that joining would lose.
    """
    document, data = read(source)
    if len(document.get("nodes", [])) < MANY or not simple(document):
        return False
    views, accessors, meshes, blocks, position = [], [], [], [], 0

    def store(table, kind, width):
        """Add a table to the file; returns the number of its accessor."""
        nonlocal position
        raw = table.tobytes()
        views.append({"buffer": 0, "byteOffset": position, "byteLength": len(raw)})
        accessors.append({"bufferView": len(views) - 1, "componentType": kind, "count": len(table), "type": width})
        blocks.append(raw)
        position += len(raw)
        return len(accessors) - 1

    for material, pieces in collect(document, data).items():
        corners, normals = (np.concatenate([piece[i] for piece in pieces]) for i in (0, 1))
        # Each piece counts its corners from 0: joined, its numbers move by the corners that come before.
        first = np.cumsum([0] + [len(piece[0]) for piece in pieces[:-1]])
        faces = np.concatenate([piece[2] + np.uint32(start) for piece, start in zip(pieces, first)])
        primitive = {"attributes": {POSITION: store(corners, 5126, "VEC3"), NORMAL: store(normals, 5126, "VEC3")},
                     "indices": store(faces.reshape(-1, 1), 5125, "SCALAR")}
        # The format asks for the limits of the places.
        accessors[primitive["attributes"][POSITION]].update(min=corners.min(0).tolist(), max=corners.max(0).tolist())
        if material is not None:
            primitive["material"] = material
        meshes.append({"primitives": [primitive]})
    # The nodes have no place of their own: the corners are already at their final one.
    made = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(meshes)))}], "nodes": [{"mesh": i} for i in range(len(meshes))],
            "meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": position}]}
    made.update({word: document[word] for word in ("materials", "extensionsUsed") if word in document})
    text = json.dumps(made).encode()
    # The format wants blocks of a multiple of 4 bytes, and spaces at the end change nothing in a JSON text.
    text += b" " * (-len(text) % 4)
    with target.open("wb") as file:
        # 28 bytes: 12 for the head of the file, and 8 before each of the two blocks.
        file.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + position) + struct.pack("<I4s", len(text), b"JSON") + text)
        file.write(struct.pack("<I4s", position, b"BIN\0"))
        for raw in blocks:
            file.write(raw)
    return True
