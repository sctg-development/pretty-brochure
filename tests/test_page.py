# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""The page: everything inside, nothing that runs, nothing from outside."""
import pytest

from pretty_brochure import BrochureError, page
from pretty_brochure.project import Project


def made(folder, body=None, **known):
    """The single page of a project, with another body when one is given."""
    if body is not None:
        (folder / "page.html").write_text(f"<html><body>{body}</body></html>")
    project = Project(folder)
    return page.single(project, project.values, known.get("pictures", {}), known.get("counts", {}))


# The name with & shows at once whether a value is written as text or as HTML.
def test_everything_inside(brochure):
    """Style, image of the style and image of the page are placed inside, and a value stays a text."""
    text = made(brochure)
    assert text.count("data:image/png;base64,") == 2 and "Ann &amp; Bob" in text
    assert "page.css" not in text and "dot.png" not in text


def test_words(brochure, tmp_path):
    """The three kinds of words. A picture given by its name takes the content of its file."""
    (tmp_path / "x.webp").write_bytes(b"picture")
    text = made(brochure, '<img src="{{picture:x}}"> {{ who }} {{parts:m}}', pictures={"x": tmp_path / "x.webp"}, counts={"m": 12})
    assert "data:image/webp;base64,cGljdHVyZQ==" in text and "Ann &amp; Bob 12" in text


# A brochure may come from a source that nobody has read, and is opened by a browser on a machine that holds secrets.
# Each line is one way to run something there, or to take a file of the machine out.
@pytest.mark.parametrize("body, message", [
    ("{{nobody}}", "nothing is known"), ("{{picture:none}}", "nothing is known"),
    ("<script>1</script>", "script"), ('<img src="img/dot.png" onload="x()">', "onload"), ('<iframe src="img/dot.png"></iframe>', "iframe"),
    ('<img src="https://example.org/x.png">', "no file"), ('<img src="../secret.png">', "outside"), ('<img src="/etc/hosts">', "outside"),
    ("<img src=img/dot.png>", "not a file of the project"), ('<img srcset="img/dot.png 2x">', "srcset"),
    ('<a href="file:///etc/hosts">x</a>', "href"), ('<a href="javascript:x()">x</a>', "href"),
    ("<style>@import 'x.css';</style>", "@import"), ('<svg><image href="https://example.org/x"/></svg>', "href"),
    ('<div style="background:url(https://example.org/x.png)">', "no file"), ('<img src="private-notes.txt">', "cannot be placed"),
    ('<meta http-equiv="Refresh" content="0;url=https://example.org">', "http-equiv"),
])
def test_refused(brochure, body, message):
    """What would run, or read something outside of the project."""
    with pytest.raises(BrochureError, match=message):
        made(brochure, body)


def test_value_is_not_html(brochure):
    """A value cannot add an element to the page."""
    (brochure / "sctg-render.yaml").write_text("version: 1\ntemplate: page.html\nvalues:\n  who: '<script>x</script>'\n")
    assert "<script>" not in made(brochure)


# The audit must not forbid an ordinary page either.
def test_links_of_the_text(brochure):
    """The reader may follow a link: it loads nothing by itself."""
    assert 'href="https://example.org"' in made(brochure, '<a href="https://example.org">site</a>')
