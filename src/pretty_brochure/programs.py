# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""The programs that do the heavy work: where they are, and how they are started.

They read models and pages that may come from a sealed source. They therefore receive a short environment: neither the key that opens the sources,
nor the tokens of a GitHub job. This does not replace a container without network, see docs/security.md.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import BrochureError

# What a program needs to start and to find its own files. Everything else stays here.
KEPT = ("PATH", "HOME", "USER", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL", "DISPLAY", "XDG_RUNTIME_DIR", "SYSTEMROOT", "LD_LIBRARY_PATH")
PLACES = {
    "FREECAD_PYTHON": ("/Applications/FreeCAD.app/Contents/Resources/bin/python",),
    "BLENDER": ("blender", "/Applications/Blender.app/Contents/MacOS/Blender"),
    "CHROME": ("google-chrome", "chromium", "chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    "JIAMI": ("jiami",),
}


def find(name):
    """Path of a program of ``PLACES``: the variable of this name first, then the usual places. Raises BrochureError when it is not found."""
    # A variable that is set and wrong must not be replaced in silence by another program.
    if os.environ.get(name):
        found = shutil.which(os.environ[name])
    else:
        found = next(filter(None, map(shutil.which, PLACES[name])), None)
        if not found and name == "CHROME":
            copies = Path.home().glob("Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell")
            found = next(map(str, sorted(copies, reverse=True)), None)
    if not found:
        raise BrochureError(f"program not found: give its path in the variable {name}")
    return found


def run(command, limit=3600, secrets=()):
    """Run a program and return what it writes. ``secrets``: names of variables that this one may read. ``limit``: seconds.

    Raises BrochureError with the end of its messages when it fails.
    """
    environment = {k: os.environ[k] for k in (*KEPT, *secrets) if k in os.environ}
    # FreeCAD has no window here.
    environment["QT_QPA_PLATFORM"] = "offscreen"
    try:
        done = subprocess.run([str(c) for c in command], capture_output=True, text=True, errors="replace", timeout=limit, env=environment)
    except subprocess.TimeoutExpired as error:
        raise BrochureError(f"{Path(str(command[0])).name} did not finish in {limit} s") from error
    if done.returncode:
        raise BrochureError(f"{Path(str(command[0])).name} failed:\n{(done.stdout + done.stderr)[-3000:]}")
    return done.stdout


def chrome(*options):
    """Run Chromium once, without window and without network, with a profile of its own."""
    with tempfile.TemporaryDirectory() as profile:
        # --no-sandbox: Chromium refuses to start as root, the usual user of a container, without it. The page holds no script, see page.py.
        # --no-proxy-server: nothing goes to the network, but Chromium would still ask the system for its proxy, and waits when the system is stuck.
        return run([find("CHROME"), "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={profile}", *options], 300)
