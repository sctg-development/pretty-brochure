# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Pictures made before: a brochure printed from them must refuse a missing, an old or a small one. No other program is needed here."""
import json

import pytest

from pretty_brochure import BrochureError
from pretty_brochure.build import RECORD, Builder, join
from pretty_brochure.project import Project

# One model in both scenes. Only the first has an image and only the second a camera, so a test can change one scene
# alone.
TEXT = """version: 1
template: p.html
models: {m: {file: build/m.FCStd, looks: [{parts: ["*"], material: steel}]}}
scenes:
  one: {content: [{model: m}, {image: screen.svg, size: [10, 10]}]}
  two: {content: [{model: m}], camera: {turn: %s}}
"""


def builder(folder, turn=10, **options):
    """A project whose model does not exist, as on the machine that only prints."""
    folder.mkdir(exist_ok=True)
    (folder / "p.html").write_text("<body><section>{{parts:m}}</section></body>")
    # Kept when it exists: a test changes this file between two calls.
    if not (folder / "screen.svg").exists():
        (folder / "screen.svg").write_text("<svg/>")
    (folder / "sctg-render.yaml").write_text(TEXT % turn)
    return Builder(Project(folder, models=False), folder / "work", **options)


def pictures(made, folder, names=("one", "two"), draft=False):
    """What `render` would write, with false pictures."""
    folder.mkdir()
    for name in names:
        (folder / f"{name}.jpg").write_bytes(b"x")
    # The description as it is now: the pictures are good until something changes in the project.
    scenes = {name: {"sketch": made.sketch(name), "draft": draft} for name in names}
    (folder / RECORD).write_text(json.dumps({"scenes": scenes, "parts": {"m": 7}}))
    return folder


def test_ready(tmp_path):
    """Good pictures are taken, with the count of the parts, without the model."""
    made = builder(tmp_path / "a")
    found, counts = made.ready(pictures(made, tmp_path / "out"))
    # 7 comes from the record: nobody can count the parts here.
    assert found["two"].name == "two.jpg" and counts == {"m": 7}


def test_refused(tmp_path):
    """Each kind of picture that must not be printed."""
    made = builder(tmp_path / "a")
    # A folder without record: nothing says what its pictures show.
    with pytest.raises(BrochureError, match=RECORD):
        made.ready(tmp_path)
    folder = pictures(made, tmp_path / "out")
    # Another camera, then another image: only the scene concerned.
    with pytest.raises(BrochureError, match="again: two: its description has changed"):
        builder(tmp_path / "a", turn=11).ready(folder)
    (tmp_path / "a" / "screen.svg").write_text("<svg></svg>")
    with pytest.raises(BrochureError, match="again: one: its description has changed"):
        builder(tmp_path / "a").ready(folder)
    # Made from the present description, so that the small size is the only fault left.
    small = pictures(builder(tmp_path / "a"), tmp_path / "small", draft=True)
    with pytest.raises(BrochureError, match="one: draft"):
        builder(tmp_path / "a").ready(small)
    # Drafts are for a draft.
    assert builder(tmp_path / "a", draft=True).ready(small)


def test_no_scene(tmp_path):
    """Pictures of another program are files of the page: no record is asked for."""
    (tmp_path / "p.html").write_text("<body></body>")
    (tmp_path / "sctg-render.yaml").write_text("version: 1\ntemplate: p.html\n")
    assert Builder(Project(tmp_path, models=False), tmp_path / "work").ready(tmp_path) == ({}, {})


def test_join(tmp_path):
    """Two machines, one scene each."""
    made = builder(tmp_path / "a")
    parts = [pictures(made, tmp_path / name, [name]) for name in ("one", "two")]
    assert join(parts, tmp_path / "all") == 2
    assert len(made.ready(tmp_path / "all")[0]) == 2
    # The folder of one machine alone is not enough for the whole brochure.
    with pytest.raises(BrochureError, match="two: missing"):
        made.ready(parts[0])
