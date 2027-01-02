# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Joining of the objects of a GLB file: places, directions and colours must stay the same."""
import json
import struct

import pytest

np = pytest.importorskip("numpy")
from pretty_brochure.engines import glb_merge  # noqa: E402


def board(path, count, **more):
    """A GLB file with ``count`` copies of one triangle, two materials, moved by 1 along x each time. Every second one is mirrored."""
    # 36 bytes of corners, 36 of directions, then the indices. The fourth index only fills up to a multiple of 4 bytes.
    corners, normals = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "<f4"), np.array([[0, 0, 1]] * 3, "<f4")
    data = corners.tobytes() + normals.tobytes() + np.array([0, 1, 2, 0], "<u2").tobytes()
    # The parent lifts everything by 5, to see that the place of a parent is not forgotten.
    # The scale of -1 along z is the mirror.
    document = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "materials": [{"name": "a"}, {"name": "b"}],
                "nodes": [{"translation": [0, 0, 5], "children": list(range(1, count + 1))}]
                + [{"mesh": i % 2, "translation": [i, 0, 0], "scale": [1, 1, -1 if i % 2 else 1]} for i in range(count)],
                "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": m}]} for m in (0, 1)],
                "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
                              {"bufferView": 0, "byteOffset": 36, "componentType": 5126, "count": 3, "type": "VEC3"},
                              {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"}],
                "bufferViews": [{"buffer": 0, "byteLength": 72}, {"buffer": 0, "byteOffset": 72, "byteLength": 6}],
                "buffers": [{"byteLength": len(data)}], **more}
    text = json.dumps(document).encode()
    text += b" " * (-len(text) % 4)
    # Written by hand and not with the module: its own writer could hide a fault of its reader.
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text
                     + struct.pack("<I4s", len(data), b"BIN\0") + data)
    return path


def test_joined_by_material(tmp_path):
    """400 objects become 2, and no triangle is lost, moved or turned inside out."""
    source, target = board(tmp_path / "a.glb", 400), tmp_path / "b.glb"
    assert glb_merge.merge(source, target)
    document, data = glb_merge.read(target)
    assert len(document["nodes"]) == 2 and document["materials"] == [{"name": "a"}, {"name": "b"}]
    pieces = glb_merge.collect(document, data)
    # The even copies have the material 0, the mirrored ones the material 1 and the opposite direction.
    for material, side in ((0, 1), (1, -1)):
        (corners, normals, faces), = pieces[material]
        assert len(faces) == 200 and np.allclose(corners[:, 2], 5) and np.allclose(normals[:, 2], side)
        # The last copies stand at 398 and 399, and the triangle is 1 wide.
        assert corners[:, 0].max() == 399 + material
        a, b, c = (corners[faces[:, i]] for i in range(3))
        # The order of the corners and the written direction must agree, for the mirrored ones too.
        assert np.allclose(np.sign(np.cross(b - a, c - a)[:, 2]), side)


def test_left_alone(tmp_path):
    """A small file, or one with pictures, goes to Blender as it is."""
    # Five objects are under the limit. With a picture, joining could lose something.
    assert not glb_merge.merge(board(tmp_path / "a.glb", 5), tmp_path / "b.glb")
    assert not glb_merge.merge(board(tmp_path / "c.glb", 400, images=[{"uri": "x.png"}]), tmp_path / "b.glb")
    assert not (tmp_path / "b.glb").exists()
    # The name is right and the content is not: the first four bytes decide.
    (tmp_path / "d.glb").write_bytes(b"something else than a model")
    with pytest.raises(ValueError, match="not a GLB"):
        glb_merge.read(tmp_path / "d.glb")
