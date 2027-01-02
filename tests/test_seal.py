# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Sealing: only the wanted files, always checked, and never two versions of one file."""
import pytest

from pretty_brochure import BrochureError, seal
from pretty_brochure.project import Project
from pretty_brochure.source import opened

# What the small brochure of conftest.py uses, without private-notes.txt.
NEEDED = {"sctg-render.yaml", "page.html", "page.css", "img/dot.png"}


def held(out, identity):
    """Names of the files that the sealed images give back."""
    with opened([out], identity) as (folder, _):
        return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_only_needed_files(brochure):
    """The notes of the author stay at home. The file used by the style is found too."""
    assert set(seal.files(Project(brochure))) == NEEDED


@pytest.mark.parametrize("tree", [False, True])
def test_life_of_a_brochure(brochure, keys, tmp_path, tree):
    """First sealing, nothing new, one change: the number of images stays right, and the whole always opens."""
    identity, recipients = keys
    out, number = tmp_path / "sealed", len(NEEDED) if tree else 1

    def again():
        """Seal the brochure as it is now."""
        return seal.seal(brochure, out, recipients, identity, tree)

    assert again() == (number, 0, 0)
    assert held(out, identity) == NEEDED
    # The names of the images are compared: a new sealing of the same file would give another name, and fill the history of git.
    before = set(out.iterdir())
    assert again() == (0, number, 0) and set(out.iterdir()) == before
    # One small change, that keeps the list of files.
    (brochure / "page.css").write_text("section { color: red; background: url(img/dot.png); }")
    assert again() == (1, number - 1, 1)
    assert len(set(out.iterdir()) & before) == number - 1 and len(list(out.iterdir())) == number
    assert held(out, identity) == NEEDED


def test_from_tree_to_zip(brochure, keys, tmp_path):
    """A change of form leaves no image of the other one."""
    identity, recipients = keys
    # Both forms together would hold the same files twice, and jiami would refuse to open them.
    seal.seal(brochure, tmp_path / "s", recipients, identity, True)
    assert seal.seal(brochure, tmp_path / "s", recipients, identity) == (1, 0, len(NEEDED))
    assert held(tmp_path / "s", identity) == NEEDED


def test_stranger(brochure, keys, tmp_path):
    """A folder that holds anything else is not touched."""
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "holiday.png").write_bytes(b"photo")
    with pytest.raises(BrochureError, match="holiday.png"):
        seal.seal(brochure, tmp_path / "s", keys[1], keys[0])
    assert (tmp_path / "s" / "holiday.png").read_bytes() == b"photo"


def test_image_of_somebody_else(brochure, keys, tmp_path):
    """An image that does not open with this key is never removed."""
    other = tmp_path / "s" / ("0" * 64 + ".png")
    other.parent.mkdir()
    other.write_bytes(b"closed")
    with pytest.raises(BrochureError):
        seal.seal(brochure, other.parent, keys[1], keys[0])
    assert [p.name for p in other.parent.iterdir()] == [other.name]


def test_private_key_inside(brochure):
    """A key sealed with the brochure would be given to all its readers."""
    # In two pieces, so that a program that looks for keys does not stop on this test.
    (brochure / "page.css").write_text("/* AGE-SECRET-KEY-" + "1 */")
    with pytest.raises(BrochureError, match="private key"):
        seal.files(Project(brochure))
