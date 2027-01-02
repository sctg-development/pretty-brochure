# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""The real programs, on the demonstration. Slow: `pytest -m programs` runs only these, `-m "not programs"` all the others."""
from pathlib import Path

import pytest

from pretty_brochure import BrochureError, page, programs
from pretty_brochure.build import Builder
from pretty_brochure.cli import main
from pretty_brochure.project import Project

# The demonstration is also the test: it cannot become false without being seen.
DEMO = Path(__file__).resolve().parent.parent / "examples" / "demo"


def needs(*names):
    """Skips the test when one of these programs is not on this computer."""
    for name in names:
        try:
            programs.find(name)
        except BrochureError:
            pytest.skip(f"{name} not found")


def test_short_environment(monkeypatch):
    """A program never receives the key nor the tokens, except the one that is allowed to."""
    # The two secrets that a job of GitHub usually has.
    monkeypatch.setenv("JIAMI_IDENTITY_KEY", "secret")
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    # `env` prints everything that it receives.
    assert "secret" not in programs.run(["/usr/bin/env"])
    assert programs.run(["/usr/bin/env"], secrets=("JIAMI_IDENTITY_KEY",)).count("secret") == 1


def test_error_of_a_program():
    """Its last messages are given, and its code is not ignored."""
    with pytest.raises(BrochureError, match="failed"):
        programs.run(["/bin/ls", "/no such folder"])


@pytest.mark.programs
def test_page_too_full(tmp_path):
    """A text that goes over the bottom of its page would be cut in the PDF."""
    needs("CHROME")
    source = tmp_path / "p.html"
    # Only the height of the text changes between the two trials.
    text = '<html><body><section style="height:300px;overflow:hidden"><p style="height:%dpx">x</p></section></body></html>'
    source.write_text(text % 200)
    page.control(source, [297, 210])
    source.write_text(text % 400)
    with pytest.raises(BrochureError, match=r"too full \[1\]"):
        page.control(source, [297, 210])


@pytest.mark.programs
def test_hidden_cut_and_links(tmp_path):
    """The parts of the demonstration, whole then cut: the wire stays whole, and the cut half is empty."""
    needs("FREECAD_PYTHON")
    # Imported here: the fast tests must run without numpy.
    import json

    import numpy as np
    # A folder of its own: a result kept from another run would hide a defect.
    builder = Builder(Project(DEMO), tmp_path, True, lambda line: None)
    assert sorted(n[0] for n in builder.parts("lamp"))[:3] == ["Base", "Cap", "Collar"] and len(builder.parts("lamp")) == 10
    mesh = builder._mesh("lamp", builder.project.scenes["section"]["content"][0])
    names, arrays = json.loads(mesh.with_suffix(".json").read_text())["parts"], np.load(mesh.with_suffix(".npz"))
    # The cut takes away y < 0. The wire has a radius of 9 mm, so its front stays below -9.
    front = {n[0]: float(arrays[f"p{i}"][..., 1].min()) for i, n in enumerate(names)}
    assert front["Base"] > -1e-3 and front["Filament"] < -9


@pytest.mark.programs
def test_demonstration(tmp_path):
    """The complete brochure, in small: two files, nothing outside, and neither path nor name of this computer inside."""
    needs("FREECAD_PYTHON", "BLENDER", "CHROME")
    assert main(["build", str(DEMO), "--draft", "--cache", str(tmp_path / "cache"), "-o", str(tmp_path / "out")]) == 0
    pdf, text = (tmp_path / "out" / f"lumen-1{suffix}" for suffix in (".pdf", ".html"))
    # Three pictures in the page, and none missing.
    assert pdf.read_bytes().startswith(b"%PDF") and text.read_text().count("data:image/webp") == 3
    # These files are published: a path would tell the name of the user and the place of the private source.
    for file in (pdf, text, *(tmp_path / "cache").glob("picture-*")):
        data = file.read_bytes()
        assert str(Path.home()).encode() not in data and str(tmp_path).encode() not in data
