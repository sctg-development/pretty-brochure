# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Things shared by the tests: a small brochure without model, and a pair of keys made for this run only."""
import shutil
import subprocess

import pytest

# A real image of one point, written here to keep a binary file out of the tests.
PIXEL = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005000"
                      "1ff89993d1d0000000049454e44ae426082")


@pytest.fixture
def brochure(tmp_path):
    """Folder of a brochure with a page, a style and one image. It needs neither FreeCAD nor Blender."""
    folder = tmp_path / "source"
    (folder / "img").mkdir(parents=True)
    (folder / "img" / "dot.png").write_bytes(PIXEL)
    (folder / "page.css").write_text("section { background: url(img/dot.png); }")
    (folder / "page.html").write_text('<html><head><link rel="stylesheet" href="page.css"></head><body><section><img src="img/dot.png">'
                                      "{{who}}<footer>end</footer></section></body></html>")
    (folder / "sctg-render.yaml").write_text("version: 1\ntemplate: page.html\nvalues:\n  who: Ann & Bob\n")
    # A file beside the brochure, that its author did not mean to publish.
    (folder / "private-notes.txt").write_text("not for you")
    return folder


@pytest.fixture(scope="session")
def keys(tmp_path_factory):
    """``(file of the private key, file of the public key)``. Skips the test when jiami is not installed."""
    # Skipped, not failed: a person who only works on the page does not need jiami.
    if not shutil.which("jiami"):
        pytest.skip("jiami is not installed")
    folder = tmp_path_factory.mktemp("keys")
    identity = folder / "identity"
    # jiami prints the public key on its error output, and the private one only in the file.
    told = subprocess.run(["jiami", "keygen", "-o", str(identity)], capture_output=True, text=True, check=True).stderr
    recipients = folder / "recipients"
    # The public key can be shown. The private one is never read by a test.
    recipients.write_text(next(word for word in told.split() if word.startswith("age1")) + "\n")
    return identity, recipients
