# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Sealing: the files of a brochure become jiami images, that can live in a public repository.

Three things go wrong when this is done by hand, and cannot be repaired in a public repository: a file that nobody can open, a private file sealed
or published by mistake, and an old image beside the new one, after which nothing opens because both hold the same file. Here, only the files that the
description names are sealed, the result is opened and compared, and only then do the old images leave.
"""
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from . import BrochureError
from .page import references
from .programs import find, run
from .project import FILE, Project
from .source import decrypt

# Name that jiami gives to its images. Anything else in the folder was put there by somebody.
IMAGE = re.compile(r"[0-9a-f]{16,128}\.png")
# This name is only seen by those who can open the image.
ARCHIVE = "brochure.zip"
# Checked here to say which file is too large. jiami would only refuse.
LIMIT = 100 << 20


def files(project):
    """Every file that the brochure needs, as names from its folder: description, template and its files, models, images of the scenes."""
    names = {FILE, project.template, *(m["file"] for m in project.models.values())}
    names |= {item["image"] for scene in project.scenes.values() for item in scene["content"] if item["image"]}
    text = project.page()
    # One level is enough: a style cannot call another one, @import is refused.
    direct = references(text)
    for name in direct:
        if name.endswith(".css"):
            direct = direct + references(project.path(name, "template").read_text(encoding="utf-8"))
    # A page must not need the network: page.py says it with a better message when the brochure is made.
    names |= {n for n in direct if "://" not in n}
    for name in names:
        data = project.path(name, "seal").read_bytes()
        if b"AGE-SECRET-KEY-" in data:
            raise BrochureError(f"seal: {name} holds a private key")
        if len(data) > LIMIT:
            raise BrochureError(f"seal: {name} is larger than 100 MiB, the limit of jiami")
    return sorted(names)


def pack(project, target):
    """The files in one zip. The same files always give the same zip: neither dates nor names of users are written in it."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as packed:
        for name in files(project):
            # A fixed date: with the real one, each run would give another zip, then a new image in the history of git for ever.
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o100644 << 16
            packed.writestr(entry, project.path(name, "seal").read_bytes())
    if target.stat().st_size > LIMIT:
        raise BrochureError("seal: the zip is larger than 100 MiB, the limit of jiami. Use --tree: one image for each file")


def _content(folder):
    """``{name: bytes}`` of all the files of a folder."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in Path(folder).rglob("*") if p.is_file()}


def seal(folder, out, recipients, identity, tree=False):
    """Seal the brochure of ``folder`` in the folder ``out``. Returns ``(number of new images, kept, removed)``.

    ``recipients``: file of public keys, one on each line. ``identity``: file of a private key among them, to check that the result opens.
    ``tree``: one image for each file instead of one zip; only the files that changed are sealed again.
    Nothing changes in ``out`` before the new images have been opened and compared.
    """
    project, out = Project(folder), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # Hidden files are strangers too: the folder is meant to be published as it is.
    present = sorted(out.iterdir())
    strangers = [p.name for p in present if not IMAGE.fullmatch(p.name)]
    if strangers:
        raise BrochureError(f"seal: {out} must only hold sealed images, and has {', '.join(strangers[:5])}")
    if out.resolve().is_relative_to(project.folder) and any((project.folder / n).resolve().is_relative_to(out.resolve()) for n in files(project)):
        raise BrochureError("seal: the brochure uses a file of the folder of the sealed images")
    with tempfile.TemporaryDirectory(prefix="pretty-brochure-") as temporary:
        work = Path(temporary)
        plain, fresh, back = (work / n for n in ("plain", "fresh", "back"))
        for new in (plain, fresh, back):
            new.mkdir()
        if tree:
            for name in files(project):
                (plain / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(project.path(name, "seal"), plain / name)
        else:
            pack(project, plain / ARCHIVE)
        # age never gives twice the same bytes. Two images cannot be compared: they are opened, and their contents are.
        wanted, kept, old = _content(plain), set(), []
        for number, image in enumerate(present):
            # One by one: this tells which image holds which file. An image that does not open belongs to somebody else, and stops everything.
            decrypt([image], work / f"old{number}", identity)
            ((name, data),) = _content(work / f"old{number}").items()
            if wanted.get(name) == data and name not in kept:
                kept.add(name)
                (plain / name).unlink()
            else:
                old.append(image)
        if any(p.is_file() for p in plain.rglob("*")):
            run([find("JIAMI"), "encrypt", "-R", recipients, "--out-dir", fresh, plain])
            decrypt([fresh], back, identity)
        if {**_content(back), **{n: wanted[n] for n in kept}} != wanted or len(list(fresh.iterdir())) != len(wanted) - len(kept):
            raise BrochureError("seal: the sealed images do not give the same files back; nothing was changed")
        # The names are fingerprints of the encrypted bytes: a new image cannot take the name of an old one.
        new = list(fresh.iterdir())
        for image in new:
            shutil.copyfile(image, out / image.name)
        # Last: an interruption before this line leaves too many images, never too few.
        for image in old:
            image.unlink()
    return len(new), len(kept), len(old)
