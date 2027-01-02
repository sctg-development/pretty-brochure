# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""The five forms of a source, and the zip files that must not be opened."""
import subprocess
import zipfile

import pytest

from pretty_brochure import BrochureError, source
from pretty_brochure.project import Project


# The zip files are made by hand here: the usual tools refuse to write such names.
def packed(path, names):
    """A zip with these names, given as ``{name: content}``."""
    with zipfile.ZipFile(path, "w") as file:
        for name, content in names.items():
            file.writestr(name, content)
    return path


# Names only, except where the bytes matter: they are compared in test_seal.py.
def content(folder):
    """Names of the files of a folder."""
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_folder(brochure):
    """A folder is used where it is, by its name or by the one of its description."""
    for given in (brochure, brochure / "sctg-render.yaml"):
        # `closed` false: the results may be kept beside the files.
        with source.opened([given]) as (folder, closed):
            assert folder == brochure.resolve() and not closed


def test_zip_with_one_folder(brochure, tmp_path):
    """What "compress this folder" gives. Nothing is left afterwards, even after an error."""
    archive = packed(tmp_path / "a.zip", {f"my brochure/{n}": (brochure / n).read_bytes() for n in content(brochure)})
    with pytest.raises(ZeroDivisionError):
        with source.opened([archive]) as (folder, closed):
            assert closed and Project(folder).values == {"who": "Ann & Bob"}
            # Any error: what matters is that the folder is erased.
            1 / 0
    assert not folder.exists()


# The four first names would write outside of the folder, on Unix or on Windows.
@pytest.mark.parametrize("names, message", [
    ({"../x": b""}, "unsafe"), ({"/x": b""}, "unsafe"), ({"a\\..\\x": b""}, "unsafe"), ({"C:x": b""}, "unsafe"),
    ({"A": b"1", "a": b"2"}, "twice"), ({"x": b""}, "no sctg-render.yaml"),
])
def test_bad_zip(tmp_path, names, message):
    """Names that leave the folder, or that are one file on some systems."""
    with pytest.raises(BrochureError, match=message):
        with source.opened([packed(tmp_path / "a.zip", names)]):
            pass


def test_zip_link(tmp_path):
    """A link would give the content of a file of the machine."""
    entry = zipfile.ZipInfo("link")
    # The kind "link" of Unix is in the high half of this number.
    entry.external_attr = 0o120777 << 16
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as file:
        file.writestr(entry, "/etc/hosts")
    with pytest.raises(BrochureError, match="link"):
        source.unzip(tmp_path / "a.zip", tmp_path / "out")


def test_zip_too_large(tmp_path, monkeypatch):
    """What is written is counted, not what the zip announces."""
    # A small limit: writing 2 GiB would make the test slow.
    monkeypatch.setattr(source, "MAX_SIZE", 1000)
    # One byte too many, which takes almost nothing once compressed: this is how such files are made.
    archive = packed(tmp_path / "a.zip", {"zeros": bytes(1001)})
    (tmp_path / "out").mkdir()
    with pytest.raises(BrochureError, match="holds more"):
        source.unzip(archive, tmp_path / "out")


# With test_folder and test_zip_with_one_folder, these are the five forms of the documentation.
@pytest.mark.parametrize("form", ["zip in an image", "folder of images", "set of images"])
def test_jiami(brochure, keys, tmp_path, form):
    """The three sealed forms give the same brochure. They are made with jiami alone, as an author could do."""
    identity, recipients = keys
    given, out = brochure, tmp_path / "sealed"
    if form == "zip in an image":
        given = packed(tmp_path / "a.zip", {n: (brochure / n).read_bytes() for n in content(brochure)})
    subprocess.run(["jiami", "encrypt", "-R", recipients, "--out-dir", out, given], check=True, capture_output=True)
    images = sorted(out.iterdir())
    assert len(images) == (1 if given != brochure else len(content(brochure)))
    with source.opened(images if form == "set of images" else [out], identity) as (folder, closed):
        assert closed and content(folder) == content(brochure)
    assert not folder.exists()


def test_key_in_variable(brochure, keys, tmp_path, monkeypatch):
    """Without a file, the key comes from the variable, as in a GitHub job. Without both, the reason is shown."""
    identity, recipients = keys
    subprocess.run(["jiami", "encrypt", "-R", recipients, "--out-dir", tmp_path / "s", brochure], check=True, capture_output=True)
    # The computer of the developer may have a real key in this variable.
    monkeypatch.delenv(source.KEY, raising=False)
    with pytest.raises(BrochureError, match="identity"):
        with source.opened([tmp_path / "s"]):
            pass
    monkeypatch.setenv(source.KEY, identity.read_text())
    with source.opened([tmp_path / "s"]) as (folder, _):
        assert content(folder) == content(brochure)
