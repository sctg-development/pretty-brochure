# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""The description: what is correct is completed, and every mistake is refused with its place."""
import ast
from pathlib import Path

import pytest

from pretty_brochure import BrochureError
from pretty_brochure.project import MATERIALS, SIDES, STUDIOS, Project, parse

# One scene: a place for words of its content, then a place for its other lines.
SCENE = "models:\n  m: {file: m.glb}\nscenes:\n  s:\n    content: [{model: m%s}]\n%s"


def write(folder, text):
    """A project with this description, a page and a file that has the name of a model."""
    (folder / "p.html").write_text("<body></body>")
    # False models: this module only looks at their names, never inside.
    (folder / "m.glb").write_bytes(b"x")
    (folder / "m.FCStd").write_bytes(b"x")
    (folder / "sctg-render.yaml").write_text("version: 1\ntemplate: p.html\n" + text)
    return folder


def test_defaults(tmp_path):
    """A scene of one line is complete."""
    project = Project(write(tmp_path, SCENE % ("", "")))
    scene = project.scenes["s"]
    # These values are also in docs/format.md: a change there needs a change here.
    assert scene["size"] == [2160, 1350] and scene["studio"]["mood"] == "light" and scene["content"][0]["show"] == ["*"]
    assert project.output == {"name": "brochure", "page": [297, 210], "quality": 90}


def test_material_like(tmp_path):
    """``like`` takes everything from the other material, except what is written."""
    # Two steps: a material can start from one of the same file.
    project = Project(write(tmp_path, "materials:\n  a: {like: steel, rough: 0.9}\n  b: {like: a, metal: 0}\n"))
    assert project.materials["b"] == {**MATERIALS["steel"], "rough": 0.9, "metal": 0}


# The message is tested too: it is all that the author has to find the mistake.
# The first lines are words and YAML, then paths, then materials, then scenes.
@pytest.mark.parametrize("text, message", [
    ("sceens: {}", "unknown word 'sceens'"),
    ("values: {a: 1}\nvalues: {a: 2}", "written twice"),
    ("values: &x {a: 1}\nmaterials: *x", "aliases"),
    ("values: {yes: 1}", "must be a word"),
    ("values: !!python/object/apply:os.system [ls]", "could not determine a constructor"),
    ("output: {name: ../x}", "not a simple name"),
    ("models:\n  m: {file: ../m.glb}", "outside of the project"),
    ("models:\n  m: {file: /etc/hosts}", "outside of the project"),
    ("models:\n  m: {file: none.glb}", "no file"),
    ("models:\n  m: {file: p.html}", "must end with"),
    ("models:\n  m: {file: m.glb, looks: [{parts: ['*'], material: gold}]}", "no material 'gold'"),
    ("materials:\n  a: {like: b}\n  b: {}", "no material 'b' above"),
    ("materials:\n  a: {metal: 2}", "from 0 to 1"),
    ("materials:\n  a: {metal: true}", "from 0 to 1"),
    ("materials:\n  a: {metal: .nan}", "from 0 to 1"),
    (SCENE % (", cut: {box: [[0, 0, 0], [1, 1, 1]]}", ""), "cannot be cut"),
    ((SCENE % (", cut: {box: [[0, 0, 0], [1, 0, 1]]}", "")).replace("m.glb", "m.FCStd"), "lowest"),
    (SCENE % (", image: x.png", ""), "either a model or an image"),
    (SCENE % ("", "    studio: {mood: disco}\n"), "not one of"),
    (SCENE % ("", "    studio: {mood: [light]}\n"), "not one of"),
    (SCENE % ("", "    moves: [{parts: ['*'], turn: {axis: [0, 0, 0], degrees: 5}}]\n"), "axis"),
])
def test_mistakes(tmp_path, text, message):
    """One mistake each time, and the words that help the author."""
    with pytest.raises(BrochureError, match=message):
        Project(write(tmp_path, text))


def test_link_outside(tmp_path):
    """A link inside the project must not give a file of the machine."""
    # The project is a folder inside the temporary one, so that the secret is really outside.
    folder = tmp_path / "in"
    folder.mkdir()
    # The secret file exists: without the check, the project would be accepted.
    (tmp_path / "secret.glb").write_bytes(b"x")
    write(folder, "models:\n  m: {file: link.glb}")
    (folder / "link.glb").symlink_to(tmp_path / "secret.glb")
    with pytest.raises(BrochureError, match="outside"):
        Project(folder)


def test_large_description():
    """A huge file is refused before it is read as YAML."""
    # Slightly more than the limit, with its two first letters.
    with pytest.raises(BrochureError, match="1 MiB"):
        parse("a: " + "x" * (1 << 20))


def test_choice_of_scenes(tmp_path):
    """A name that fits nothing is an error, not an empty result."""
    project = Project(write(tmp_path, SCENE % ("", "")))
    # None, a pattern: both give everything here, in the order of the file.
    assert project.pictures() == project.pictures(["s*"]) == ["s"]
    with pytest.raises(BrochureError, match="no scene"):
        project.pictures(["x"])


def test_same_words_as_blender():
    """The names of the studios and of the sides are written in two files, because neither can load the other."""
    # Read as text: the engine only runs inside Blender.
    engine = (Path(__file__).resolve().parent.parent / "src/pretty_brochure/engines/blender_render.py").read_text(encoding="utf-8")
    tables = {n.targets[0].id: n.value for n in ast.parse(engine).body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Dict)}
    assert [k.value for k in tables["STUDIOS"].keys] == list(STUDIOS) and [k.value for k in tables["FACING"].keys] == list(SIDES)


def test_manual_names_everything():
    """Every ready material, studio and side is in the manual, or an author could not know it."""
    manual = (Path(__file__).resolve().parent.parent / "docs" / "format.md").read_text(encoding="utf-8")
    assert [word for word in (*MATERIALS, *STUDIOS, *SIDES) if f"`{word}`" not in manual] == []


def test_pictures_without_page(tmp_path):
    """A description without template can make pictures. Only what needs the page refuses it."""
    write(tmp_path, "")
    (tmp_path / "sctg-render.yaml").write_text("version: 1\n" + SCENE % ("", ""))
    project = Project(tmp_path)
    assert list(project.scenes) == ["s"]
    with pytest.raises(BrochureError, match="template"):
        project.page()
