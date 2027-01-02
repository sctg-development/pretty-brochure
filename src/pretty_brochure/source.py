# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Where the files of a brochure come from. The five forms all end as a folder that holds ``sctg-render.yaml``:

    a folder, a zip file, a jiami image that holds a zip, a jiami image that holds one file of a tree, a set or a folder of jiami images.

What was sealed is only opened in a temporary folder, erased at the end: it must never stay on the disk of a shared machine.
"""
import contextlib
import shutil
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath

from . import BrochureError
from .programs import find, run
from .project import FILE

# Limits of a zip once open. A few kilobytes can hold terabytes of zeros.
MAX_FILES, MAX_SIZE = 10_000, 2 << 30
# Name chosen by jiami. A job of GitHub gives the key this way, without a file.
KEY = "JIAMI_IDENTITY_KEY"


def unzip(archive, folder):
    """Open a zip in ``folder``, which must be empty. Refuses a name that leaves the folder, a link, two names for one file, and a huge content."""
    folder = Path(folder)
    try:
        with zipfile.ZipFile(archive) as packed:
            # The folders are not needed: they are made with their files. This also ignores their access rights.
            entries = [e for e in packed.infolist() if not e.is_dir()]
            if len(entries) > MAX_FILES:
                raise BrochureError(f"the zip holds more than {MAX_FILES} files")
            # Everything is checked while it is opened: the caller erases the folder when an error comes in the middle.
            seen, left = set(), MAX_SIZE
            for entry in entries:
                name = PurePosixPath(entry.filename)
                # A backslash or a colon is a folder or a disk on Windows, and an ordinary letter elsewhere: refused everywhere.
                if name.is_absolute() or ".." in name.parts or any(c in entry.filename for c in "\\:\0"):
                    raise BrochureError(f"the zip holds an unsafe name: {entry.filename!r}")
                if stat.S_ISLNK(entry.external_attr >> 16):
                    raise BrochureError(f"the zip holds a link: {entry.filename!r}")
                # Two names that only differ by capitals or by the coding of an accent are one file on macOS and Windows.
                same = unicodedata.normalize("NFC", str(name)).casefold()
                if same in seen:
                    raise BrochureError(f"the zip holds {entry.filename!r} twice")
                seen.add(same)
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                # "x" refuses a file that exists: a last net under the check of the names.
                with packed.open(entry) as source, open(target, "xb") as file:
                    # The size announced by the zip can be false: what is really written is counted.
                    while block := source.read(1 << 20):
                        left -= len(block)
                        if left < 0:
                            raise BrochureError("the zip holds more than 2 GiB")
                        file.write(block)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError) as error:
        raise BrochureError(f"cannot open the zip: {error}") from error


def decrypt(images, folder, identity=None):
    """Open jiami images, or folders of them, in ``folder``. ``identity``: file of the private key; without it, the variable JIAMI_IDENTITY_KEY.

    The messages of jiami give the names of the files, which are private: they are not shown, except when it fails.
    """
    run([find("JIAMI"), "decrypt", *(["-i", identity] if identity else []), "-d", folder, *images], secrets=() if identity else (KEY,))


def _root(folder):
    """Folder of the description: ``folder``, or the only folder inside it, which is what "compress this folder" gives."""
    # The description at the top wins: folders beside it are its own files.
    if (folder / FILE).is_file():
        return folder
    # macOS adds a folder of its own in the zip files that it makes.
    inside = [p for p in folder.iterdir() if p.is_dir() and p.name != "__MACOSX"]
    if len(inside) == 1 and (inside[0] / FILE).is_file():
        return inside[0]
    raise BrochureError(f"no {FILE} in this source")


@contextlib.contextmanager
def opened(inputs, identity=None):
    """Give ``(folder of the brochure, True when it was packed)`` for the length of a ``with``. Whatever happens, what was opened is erased."""
    # Checked before anything is opened: jiami would give its own message, less clear.
    paths = [Path(p) for p in inputs]
    for path in paths:
        if not path.exists():
            raise BrochureError(f"no file or folder {str(path)!r}")
    first = paths[0]
    # The description itself is accepted: it is what people click on.
    if len(paths) == 1 and first.name == FILE:
        first = first.parent
    if len(paths) == 1 and first.is_dir() and (first / FILE).is_file():
        yield first.resolve(), False
        return
    # mkdtemp gives a folder that only this user can read.
    work = Path(tempfile.mkdtemp(prefix="pretty-brochure-"))
    try:
        # A plain zip counts as packed: nothing of it is left on the disk either.
        if len(paths) == 1 and first.suffix == ".zip":
            unzip(first, work)
        elif all(p.is_dir() or p.suffix == ".png" for p in paths):
            closed = work / "closed"
            closed.mkdir()
            decrypt(paths, closed, identity)
            files = [p for p in closed.rglob("*") if p.is_file()]
            inside = closed
            if len(files) == 1 and files[0].suffix == ".zip":
                inside = work / "open"
                inside.mkdir()
                unzip(files[0], inside)
            yield _root(inside).resolve(), True
            return
        else:
            raise BrochureError(f"a source is a folder with {FILE}, a zip, or jiami images (.png)")
        yield _root(work).resolve(), True
    finally:
        # A file that cannot be erased must not hide the error that ended the work.
        shutil.rmtree(work, ignore_errors=True)
