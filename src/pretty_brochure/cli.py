# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Command line. Every mistake of the author ends with one line on the error output and the code 1."""
import argparse
import sys
import tempfile
from pathlib import Path

from . import BrochureError, __version__
from .build import Builder, join
from .project import Project
from .seal import seal
from .source import opened


# The texts of this function are the help of the program: they are written for the author of a brochure, not for a developer.
def _arguments():
    """Description of the commands."""
    parser = argparse.ArgumentParser(prog="pretty-brochure", description="Product brochure from FreeCAD models and one YAML file")
    parser.add_argument("--version", action="version", version=__version__)
    # Without `required`, a call without command would do nothing and return a success.
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text):
        """One command that reads a brochure in any of its forms."""
        made = commands.add_parser(name, help=text, description=text)
        # Several values: a set of jiami images is given by its files, as the shell writes them for `sealed/*.png`.
        made.add_argument("source", nargs="+", help="folder, zip, or jiami images (files or folders)")
        # A path only. The key itself must never be typed here: the command line of a program is visible to the others.
        made.add_argument("-i", "--identity", help="file of the private key; without it, the variable JIAMI_IDENTITY_KEY is used")
        return made

    build = command("build", "Make the PDF and the HTML")
    render = command("render", "Make the pictures only, for a look at a scene")
    # Several scenes are asked for by a pattern: `--scene 'board-*'`.
    render.add_argument("--scene", action="append", default=[], help="name or pattern; can be repeated; all the scenes without it")
    # The slow part can be done apart, on a machine with a graphics processor, and kept in git.
    build.add_argument("--pictures", metavar="DIR", help="use the pictures that `render` wrote in this folder: needs a Chromium only")
    # Same options for both, so that a trial with `render` prepares the pictures of `build`.
    for made in (build, render):
        made.add_argument("-o", "--out", default="brochure", help="folder of the results (default: brochure)")
        made.add_argument("--draft", action="store_true", help="small pictures, in a few seconds each")
        # The warning is in the help because a workflow of GitHub offers to keep such a folder, and everybody can read it there.
        made.add_argument("--cache", help="folder of the intermediate results. Never publish it: it holds the shapes of the models")
    # Fast, needs no program: made for the first step of a workflow, and for an editor.
    command("check", "Read the description and its files, without making anything")
    command("parts", "Names of the parts of a model, to write the rules").add_argument("--model", required=True)
    # Several machines can share the scenes: each one gives a folder.
    join = commands.add_parser("join", help="Put together the folders of several `render`")
    join.add_argument("folders", nargs="+")
    join.add_argument("-o", "--out", required=True)
    close = commands.add_parser("seal", help="Encrypt a brochure with jiami, for a public repository")
    close.add_argument("folder", help="folder with sctg-render.yaml")
    close.add_argument("-R", "--recipients", required=True, help="file of public keys, one on each line")
    # Needed even to seal: without opening the result, nobody knows that it can be opened.
    close.add_argument("-i", "--identity", required=True, help="file of the private key of one of them, to check that the result opens")
    close.add_argument("-o", "--out", required=True, help="folder that only holds the sealed images")
    close.add_argument("--tree", action="store_true", help="one image for each file, instead of one zip")
    return parser


def _work(words):
    """Do what the command line asks."""
    # Apart from the others: it starts from a plain folder only, and makes no picture.
    if words.command == "seal":
        new, kept, removed = seal(words.folder, words.out, words.recipients, words.identity, words.tree)
        print(f"sealed: {new} new, {kept} unchanged, {removed} removed")
        return
    if words.command == "join":
        print(f"{join(words.folders, words.out)} pictures")
        return
    with opened(words.source, words.identity) as (folder, packed), tempfile.TemporaryDirectory(prefix="pretty-brochure-") as temporary:
        # Every mistake of the description is found here, before the first slow program.
        # Ready pictures: the models are often not on this machine, and nothing reads them.
        project = Project(folder, models=not getattr(words, "pictures", None))
        if words.command == "check":
            print(f"{len(project.scenes)} scenes, {len(project.models)} models: the description is correct")
            return
        # What comes from a sealed source must leave no trace: its results are only kept when the user names a folder.
        # Only `build` and `render` have this option; the other commands take the usual folder.
        kept = getattr(words, "cache", None)
        work = Path(kept) if kept else Path(temporary) if packed else folder / ".pretty-brochure"
        builder = Builder(project, work, getattr(words, "draft", False))
        if words.command == "parts":
            for names in builder.parts(words.model):
                print("  ".join(names))
        elif words.command == "render":
            builder.render(project.pictures(words.scene), words.out)
        else:
            for target in builder.brochure(words.out, words.pictures):
                print(f"  {target}  {target.stat().st_size / 1e6:.1f} MB")


def main(words=None):
    """Entry point. ``words``: the command line, that of the process without it. Returns the exit code."""
    try:
        _work(_arguments().parse_args(words))
    # Any other exception is a defect of this program: its complete trace must be seen.
    except BrochureError as error:
        print(f"pretty-brochure: {error}", file=sys.stderr)
        return 1
    # The usual codes: 0 for a success, 1 for a mistake of the author. argparse uses 2 for a wrong command line.
    return 0


if __name__ == "__main__":
    sys.exit(main())
