# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""The page: values written in the template, every file placed inside it, control of the pages, then PDF.

The PDF is printed from the same single file that is published as HTML, so both always say the same thing. Only the format of the pictures changes:
Chromium keeps a JPEG as it is in a PDF, but opens a WebP and stores it ten times larger.
"""
import base64
import html
import json
import re
from html.parser import HTMLParser
from urllib.parse import unquote

from . import BrochureError
from .programs import chrome

# Kinds of files that only show something. An HTML or JavaScript file is refused by its absence from this list.
KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
WORD = re.compile(r"\{\{\s*([A-Za-z0-9_-]+)(?::([A-Za-z0-9_-]+))?\s*\}\}")
# Files of the page: attributes that show something, and url() of a style. The quotes are part of the template rules, see docs/template.md.
LINK = re.compile(r"""(?P<before>\b(?:src|poster)\s*=\s*)(?P<q>["'])(?P<a>.*?)(?P=q)|url\(\s*(?P<p>["']?)(?P<b>[^"')]+)(?P=p)\s*\)""", re.S | re.I)
STYLE = re.compile(r"""<link\b(?=[^>]*\brel=["']stylesheet["'])[^>]*\bhref=["']([^"']+)["'][^>]*>""", re.I)
# Run by the browser on the complete page. --dump-dom only gives the page back: the result is written in an attribute of its body.
# One pixel of margin: the browser rounds. An element of the class "bleed" goes over the edge on purpose.
CONTROL = """<script>addEventListener('load', () => {
  const broken = [...document.images].filter(i => !i.naturalWidth).map(i => i.alt || i.src.slice(0, 60));
  const full = [...document.querySelectorAll('section')].map((s, i) => {
    const foot = s.querySelector('footer');
    const end = foot ? foot.getBoundingClientRect().top : s.getBoundingClientRect().bottom;
    return [...s.querySelectorAll(':scope > *:not(footer):not(.bleed), :scope > *:not(footer):not(.bleed) *')]
      .some(e => e.getBoundingClientRect().bottom > end + 1) ? i + 1 : 0;
  }).filter(Boolean);
  document.body.setAttribute('data-control', JSON.stringify({broken, full}));
});</script>"""


class _Audit(HTMLParser):
    """Refuses what is not a still page: programs, frames, forms, and any file that is not inside the page."""

    BANNED = {"script", "iframe", "frame", "object", "embed", "form", "base", "applet", "portal", "link"}
    # These attributes load or open something. A link of the text, <a href>, is only followed when the reader wants it.
    LOADING = {"src", "poster", "srcset", "data", "background", "action", "formaction", "xlink:href", "ping"}

    def handle_starttag(self, tag, attrs):
        """Check one element. Also called by the parser for ``<br/>``."""
        if tag in self.BANNED:
            raise BrochureError(f"template: <{tag}> is not allowed")
        for name, value in attrs:
            value = (value or "").strip()
            safe = value.startswith(("data:", "#"))
            if name.startswith("on") or (tag == "meta" and name == "http-equiv" and value.lower() == "refresh"):
                raise BrochureError(f"template: {name} is not allowed in <{tag}>")
            if name in self.LOADING and not safe:
                raise BrochureError(f"template: {name}={value[:80]!r} in <{tag}> is not a file of the project")
            if name == "href" and not safe and not (tag == "a" and value.startswith(("https://", "mailto:"))):
                raise BrochureError(f"template: href={value[:80]!r} in <{tag}> is not allowed")


def fill(text, values, pictures, counts):
    """Replace ``{{name}}`` by a value, ``{{picture:name}}`` by the file of a scene and ``{{parts:name}}`` by the number of parts of a model.

    A value is a text and never becomes an element of the page. Raises BrochureError for an unknown word.
    """
    def word(match):
        """Text that replaces one ``{{...}}``."""
        kind, name = match.groups()
        known = {"picture": pictures, "parts": counts}.get(kind, {}) if name else values
        key = name or kind
        if key not in known:
            raise BrochureError(f"template: nothing is known for {match.group(0)}")
        # The place in the page can be an attribute: the quotes are written as entities too, which `escape` does by default.
        return html.escape(str(known[key]))
    return WORD.sub(word, text)


def _data(path):
    """Content of a file as an address that holds it entirely."""
    kind = KINDS.get(path.suffix.lower())
    if not kind:
        raise BrochureError(f"template: {path.name}: this kind of file cannot be placed in the page")
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def references(text):
    """Names of the files that a page or a style uses. A complete ``data:`` address and ``{{...}}`` are not files."""
    names = STYLE.findall(text) + [m["a"] if m["a"] is not None else m["b"] for m in LINK.finditer(text)]
    return sorted({n.strip() for n in names if not n.strip().startswith(("data:", "#", "{{"))})


def single(project, values, pictures, counts):
    """The whole brochure as one text. ``pictures``: ``{scene: path of its file}``. Raises BrochureError when it needs anything from outside."""
    text = project.page()

    def style(match):
        """Content of a style sheet, in place of the link to it. Its own files are counted from the folder of the page: see docs/template.md."""
        return f"<style>{project.path(match.group(1), 'template', ('.css',)).read_text(encoding='utf-8')}</style>"

    # The pictures are named, not placed, at this step: their data must not be searched for words.
    text = fill(STYLE.sub(style, text), values, {name: f"picture:{name}" for name in pictures}, counts)
    if re.search(r"@import|expression\s*\(", text, re.I):
        raise BrochureError("template: @import is not allowed in a style")

    def place(match):
        """The same attribute or ``url()`` with the content of its file."""
        inside = match["a"] is not None
        name = html.unescape(match["a"] if inside else match["b"]).strip()
        if name.startswith(("data:", "#")):
            return match.group(0)
        if name.startswith("picture:"):
            address = _data(pictures[name.removeprefix("picture:")])
        else:
            address = _data(project.path(unquote(name), "template"))
        return f'{match["before"]}"{address}"' if inside else f"url({match['p']}{address}{match['p']})"

    text = LINK.sub(place, text)
    # Last, on the final text: whatever the way a dangerous element came in, it is seen.
    audit = _Audit()
    audit.feed(text)
    audit.close()
    return text


def control(source, size):
    """Open the page once and look at it as it will be printed. ``size``: width and height in mm.

    Raises BrochureError when a picture does not open, or when a ``<section>`` goes over its footer: the PDF would cut the text without a word.
    """
    text = source.read_text(encoding="utf-8")
    # The control adds a script, so it works on a copy: the published page must have none.
    trial = source.with_name("control.html")
    trial.write_text(text.replace("</body>", CONTROL + "</body>") if "</body>" in text else text + CONTROL, encoding="utf-8")
    # A browser counts 96 pixels for an inch of 25.4 mm.
    width, height = (round(side / 25.4 * 96) for side in size)
    page = chrome("--virtual-time-budget=20000", f"--window-size={width},{height}", "--dump-dom", trial.as_uri())
    trial.unlink()
    found = re.search(r'data-control="([^"]*)"', page)
    if not found:
        raise BrochureError("the browser did not open the page")
    result = json.loads(html.unescape(found.group(1)))
    if result["broken"] or result["full"]:
        raise BrochureError(f"brochure incomplete: pictures that do not open {result['broken']}, pages too full {result['full']}")


def to_pdf(source, target):
    """Print the page. Its style gives the size of the paper. The time limit lets the pictures open."""
    chrome("--no-pdf-header-footer", "--virtual-time-budget=20000", f"--print-to-pdf={target}", source.as_uri())
    if not target.is_file():
        raise BrochureError("the browser printed nothing")


def to_png(image, target, size):
    """Picture of an SVG file for a scene. ``size``: width and height in mm. About 19 points for each mm, 8192 at most on a side."""
    width, height = (max(1, round(side / 25.4 * 96)) for side in size)
    zoom = min(5, 8192 / max(width, height))
    wrapper = target.with_suffix(".html")
    wrapper.write_text(f'<style>body{{margin:0}}img{{width:{width}px;height:{height}px;display:block}}</style><img src="{_data(image)}">',
                       encoding="utf-8")
    # The background stays transparent: a print can be laid on a clear plate.
    chrome(f"--screenshot={target}", f"--window-size={width},{height}", f"--force-device-scale-factor={zoom}",
           "--default-background-color=00000000", "--virtual-time-budget=5000", wrapper.as_uri())
    wrapper.unlink()
