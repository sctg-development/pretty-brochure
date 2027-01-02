# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Reading of ``sctg-render.yaml``: every word is checked before a slow program starts.

The file is a DESCRIPTION. It holds no code, no command and no path outside of its folder: a brochure can come from a sealed source that nobody has
read, and be built on a machine that holds secrets. Any word that is not in the tables below is an error, so that a typing mistake is seen at once.
"""
import re
from pathlib import Path

import yaml

from . import BrochureError
from .engines.naming import matches

FILE = "sctg-render.yaml"
# Nobody writes a longer description by hand. A larger one would only serve to block the program.
MAX_BYTES = 1 << 20
# Such a name can become a file name on every system, without a space, a dot at the start or a path.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

# Look of a material: linear colour, then values from 0 to 1. "grain" is a size in mm. Chosen by eye on real brochures, not measured.
PLAIN = {"colour": [0.5, 0.5, 0.5], "metal": 0.0, "rough": 0.5, "coat": 0.0, "clear": 0.0, "glow": [0, 0, 0], "grain": 0.0, "relief": 0.0}
MATERIALS = {name: {**PLAIN, **look} for name, look in {
    "plain": {},
    "white_plastic": {"colour": [0.75, 0.75, 0.73], "rough": 0.4},
    "grey_plastic": {"colour": [0.17, 0.18, 0.195], "rough": 0.42},
    "black_plastic": {"colour": [0.016, 0.016, 0.018], "rough": 0.42},
    "rubber": {"colour": [0.02, 0.02, 0.02], "rough": 0.65},
    "steel": {"colour": [0.64, 0.63, 0.62], "metal": 1, "rough": 0.24},
    "satin_steel": {"colour": [0.62, 0.63, 0.64], "metal": 1, "rough": 0.38},
    "aluminium": {"colour": [0.72, 0.73, 0.75], "metal": 1, "rough": 0.30},
    "black_aluminium": {"colour": [0.030, 0.032, 0.038], "metal": 0.55, "rough": 0.34},
    "brass": {"colour": [0.80, 0.58, 0.25], "metal": 1, "rough": 0.25},
    "copper": {"colour": [0.75, 0.35, 0.20], "metal": 1, "rough": 0.28},
    "painted": {"colour": [0.50, 0.52, 0.51], "rough": 0.5, "coat": 0.15, "grain": 0.8, "relief": 0.03},
    "ceramic": {"colour": [0.80, 0.77, 0.70], "rough": 0.38, "coat": 0.25},
    "cement": {"colour": [0.56, 0.47, 0.37], "rough": 0.85, "grain": 0.6, "relief": 0.16},
    "paper": {"colour": [0.86, 0.85, 0.76], "rough": 0.9},
    "glass": {"colour": [0.97, 0.99, 0.98], "rough": 0.0, "clear": 1},
    "acrylic": {"colour": [0.96, 0.98, 1.0], "rough": 0.01, "clear": 1},
    "hot_wire": {"colour": [0.10, 0.06, 0.04], "rough": 0.7, "glow": [1.5, 0.40, 0.012]},
}.items()}
# Repeated here because this module must not load Blender: the values are in engines/blender_render.py.
STUDIOS = ("light", "dark", "warm", "blue")
SIDES = ("front", "back", "left", "right", "top", "bottom")


class _Loader(yaml.SafeLoader):
    """Safe loader that also refuses a key written twice: YAML would keep the last one without a word."""

    def construct_mapping(self, node, deep=False):
        """Mapping of ``node``; raises BrochureError for a repeated key."""
        seen = set()
        for key, _ in node.value:
            # YAML reads yes, no, 12 or null as other things than words: the author sees it here, not as a strange error later.
            word = self.construct_object(key, deep=True)
            if not isinstance(word, str):
                raise BrochureError(f"line {key.start_mark.line + 1}: {word!r} must be a word; put it in quotes")
            if word in seen:
                raise BrochureError(f"line {key.start_mark.line + 1}: {word!r} is written twice")
            seen.add(word)
        return super().construct_mapping(node, deep)


def parse(text):
    """YAML ``text`` as plain dictionaries, lists, words and numbers. Raises BrochureError with the line of the mistake."""
    if len(text.encode()) > MAX_BYTES:
        raise BrochureError(f"{FILE} is larger than 1 MiB")
    try:
        # An alias can make a short file grow without limit once it is read. "like", for materials, gives what an author needs.
        # A first reading, without building anything: this is where the aliases can still be seen.
        for event in yaml.parse(text, _Loader):
            if isinstance(event, yaml.AliasEvent):
                raise BrochureError(f"line {event.start_mark.line + 1}: aliases (*name) are not allowed")
        return yaml.load(text, _Loader)
    except yaml.YAMLError as error:
        raise BrochureError(f"{FILE}: {error}") from error


# --- Checks of one value -------------------------------------------------------------------------------------------------------------
# Each function takes the place of the value in the file, for the message, and the value; it returns the value to use.
def _number(low=-1e6, high=1e6):
    """Check of a number between two limits, both included."""
    def check(where, value):
        """The number as a float. True and False are refused: Python counts them as 1 and 0."""
        # The comparison also refuses .nan and .inf, which YAML accepts as numbers.
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise BrochureError(f"{where}: a number from {low:g} to {high:g} is needed, not {value!r}")
        return float(value)
    return check


def _several(check, count=None, least=1):
    """Check of a list whose values all pass ``check``. ``count``: exact length."""
    def whole(where, value):
        """The list, each value checked."""
        if not isinstance(value, list) or (count is not None and len(value) != count) or len(value) < least:
            raise BrochureError(f"{where}: a list of {count or 'one or more'} values is needed")
        # The place is counted from 0, as in the error messages of most programs.
        return [check(f"{where}[{i}]", item) for i, item in enumerate(value)]
    return whole


def _choice(*words):
    """Check of a word taken from a short list."""
    def check(where, value):
        """The word itself."""
        # A list cannot be looked for in a set: the kind is tested first.
        if not isinstance(value, str) or value not in words:
            raise BrochureError(f"{where}: {value!r} is not one of {', '.join(words)}")
        return value
    return check


def _yes_no(where, value):
    """True or False, nothing else."""
    if not isinstance(value, bool):
        raise BrochureError(f"{where}: true or false is needed")
    return value


def _text(where, value):
    """Free text. A number is accepted, because YAML reads ``year: 2026`` as one."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise BrochureError(f"{where}: a text is needed")
    return str(value)


def _table(words, needed=()):
    """Check of a group of words: ``words`` is ``{word: (check, value when it is not written)}``. ``needed`` ones have no default."""
    def check(where, value):
        """The complete group, with the defaults."""
        if not isinstance(value, dict):
            raise BrochureError(f"{where}: a group of words is needed: {', '.join(words)}")
        # Before the missing words: "modle" gives "unknown word", which helps more than "model is missing".
        for word in value:
            if word not in words:
                raise BrochureError(f"{where}: unknown word {word!r}. Known: {', '.join(words)}")
        for word in needed:
            if word not in value:
                raise BrochureError(f"{where}: {word!r} is missing")
        # A default is not checked: it is written below, in the form that the engines expect.
        return {word: test(f"{where}.{word}", value[word]) if word in value else default for word, (test, default) in words.items()}
    return check


def _named(check):
    """Check of a group whose words are names chosen by the author."""
    def whole(where, value):
        """``{name: checked value}``. The names become names of files: only simple letters are accepted."""
        if not isinstance(value, dict) or not value:
            raise BrochureError(f"{where}: at least one name is needed")
        # All the names first: a wrong one is reported before the mistakes inside its group.
        for name in value:
            if not NAME.fullmatch(name):
                raise BrochureError(f"{where}: {name!r} is not a simple name (letters, digits, - and _)")
        return {name: check(f"{where}.{name}", item) for name, item in value.items()}
    return whole


# The tables follow, from the smallest group to the whole file. They ARE the format: docs/format.md must say the same thing.
_UNIT = _number(0, 1)
_POINT = _several(_number(), 3)
_PATTERNS = _several(_text)
_LOOKS = _several(_table({"parts": (_PATTERNS, None), "material": (_text, None)}, ("parts", "material")), least=0)
# `through` has a default because most turns are around an axis that passes by the origin of the model.
_TURN = _table({"axis": (_POINT, None), "degrees": (_number(-360, 360), None), "through": (_POINT, [0.0, 0.0, 0.0])}, ("axis", "degrees"))
# None means "not written": the value then comes from the material named by `like`.
_MATERIAL = _table({"like": (_text, "plain"), "colour": (_several(_UNIT, 3), None), "metal": (_UNIT, None), "rough": (_UNIT, None),
                    "coat": (_UNIT, None), "clear": (_UNIT, None), "glow": (_several(_number(0, 100), 3), None),
                    "grain": (_number(0, 100), None), "relief": (_UNIT, None)})
# Several kinds of content share one list, so that the order of the author is kept. `_content` checks that each line has one kind only.
_CONTENT = _table({
    "model": (_text, None), "show": (_PATTERNS, ["*"]), "hide": (_PATTERNS, []), "looks": (_LOOKS, []),
    "cut": (_table({"box": (_several(_POINT, 2), None), "except": (_PATTERNS, [])}, ("box",)), None),
    "image": (_text, None), "name": (_text, None), "at": (_POINT, [0.0, 0.0, 0.0]), "size": (_several(_number(0.01), 2), None),
    "facing": (_choice(*SIDES), "front"), "glow": (_number(0, 100), 0.0), "turn": (_TURN, None)})
# A narrow view, 22 degrees, taken from far: a wide one would make a small product look huge and deformed.
_CAMERA = _table({"turn": (_number(-360, 360), 25.0), "tilt": (_number(-89, 89), 15.0), "angle": (_number(1, 120), 22.0),
                  "zoom": (_number(0.05, 20), 0.92), "shift": (_POINT, [0.0, 0.0, 0.0]), "offset": (_several(_number(-1, 1), 2), [0.0, 0.0]),
                  "blur": (_number(0, 100), 0.0), "subject": (_PATTERNS, ["*"])})
# `power` acts on the lamps only, `exposure` on the whole picture, background included.
_STUDIO = _table({"mood": (_choice(*STUDIOS), "light"), "power": (_number(0, 50), 1.0), "floor": (_yes_no, True),
                  "exposure": (_number(-10, 10), 0.0)})
# The limits of `size` keep a wrong number from filling the memory. 2160 x 1350 prints well on the whole width of an A4 page.
_SCENE = _table({
    "content": (_several(_CONTENT), None), "camera": (_CAMERA, _CAMERA("", {})), "studio": (_STUDIO, _STUDIO("", {})),
    "size": (_several(_number(16, 8192), 2), [2160.0, 1350.0]),
    "moves": (_several(_table({"parts": (_PATTERNS, None), "by": (_POINT, [0.0, 0.0, 0.0]), "turn": (_TURN, None)}, ("parts",)), least=0), [])},
    ("content",))
# Scenes are not needed: a brochure can use ready pictures only. The template neither: `render` makes pictures without a page.
_ROOT = _table({
    "version": (_number(1, 1), None), "template": (_text, None), "values": (_named(_text), {}),
    "models": (_named(_table({"file": (_text, None), "looks": (_LOOKS, []), "kicad": (_yes_no, False), "tolerance": (_number(0.001, 10), 0.05)},
                             ("file",))), {}),
    "materials": (_named(_MATERIAL), {}), "scenes": (_named(_SCENE), {}),
    "output": (_table({"name": (_text, "brochure"), "page": (_several(_number(20, 2000), 2), [297.0, 210.0]),
                       "quality": (_number(1, 100), 90.0)}), {"name": "brochure", "page": [297.0, 210.0], "quality": 90.0})},
    ("version",))


class Project:
    """A checked description. ``folder``: where the files are. The groups of the file are attributes, complete with their defaults."""

    def __init__(self, folder, models=True):
        """Read and check ``folder/sctg-render.yaml``. Raises BrochureError for the first mistake found.

        ``models``: False when the pictures are ready. The files of the models may then be missing: many projects make them and do not keep them.
        """
        self.folder = Path(folder).resolve()
        try:
            text = (self.folder / FILE).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise BrochureError(f"cannot read {FILE}: {error}") from error
        known = _ROOT(FILE, parse(text))
        self.template, self.values, self.models, self.scenes, self.output = (known[k] for k in ("template", "values", "models", "scenes", "output"))
        if not NAME.fullmatch(self.output["name"]):
            raise BrochureError(f"output.name: {self.output['name']!r} is not a simple name")
        # Materials first: the models and the scenes name them.
        self.materials = self._materials(known["materials"])
        if self.template:
            self.path(self.template, "template")
        for name, model in self.models.items():
            self.path(model["file"], f"models.{name}", (".FCStd", ".glb"), models)
            self._look_names(model["looks"], f"models.{name}.looks")
        # What one table cannot say: links between groups, and files that must exist.
        for name, scene in self.scenes.items():
            for i, item in enumerate(scene["content"]):
                self._content(item, f"scenes.{name}.content[{i}]")
            for i, move in enumerate(scene["moves"]):
                self._turn(move["turn"], f"scenes.{name}.moves[{i}]")

    def page(self):
        """Text of the template. Raises BrochureError when the description has none: it can then only make pictures."""
        if not self.template:
            raise BrochureError("'template' is missing: only the command render works without a page")
        return self.path(self.template, "template").read_text(encoding="utf-8")

    def path(self, name, where, kinds=None, needed=True):
        """Complete path of a file of the project. Raises BrochureError when it is missing, outside of the folder, or of another kind.
        ``needed``: False accepts a file that is not there; the two other rules stay.

        ``resolve`` follows the links: a link cannot be used to read a file of the machine and print it in the brochure.
        """
        # Compared after `resolve`: the text "a/../../x" would pass a comparison of words.
        path = (self.folder / name).resolve()
        if Path(name).is_absolute() or not path.is_relative_to(self.folder):
            raise BrochureError(f"{where}: {name!r} is outside of the project")
        if needed and not path.is_file():
            raise BrochureError(f"{where}: no file {name!r}")
        # With capitals on purpose: ".fcstd" would be found on macOS and missing on the Linux machine of a workflow.
        if kinds and not name.endswith(kinds):
            raise BrochureError(f"{where}: {name!r} must end with {' or '.join(kinds)}")
        return path

    def _materials(self, own):
        """Ready materials and those of the author, each complete. ``like`` may name a material written above, never one below."""
        known = dict(MATERIALS)
        # In the order of the file, so that a circle of `like` cannot exist.
        for name, look in own.items():
            if look["like"] not in known:
                raise BrochureError(f"materials.{name}: no material {look['like']!r} above. Ready ones: {', '.join(MATERIALS)}")
            known[name] = {**known[look["like"]], **{k: v for k, v in look.items() if v is not None and k != "like"}}
        return known

    def _look_names(self, looks, where):
        """Every material used must exist."""
        for rule in looks:
            if rule["material"] not in self.materials:
                raise BrochureError(f"{where}: no material {rule['material']!r}. Known: {', '.join(self.materials)}")

    @staticmethod
    def _turn(turn, where):
        """An axis without length has no direction."""
        if turn and not any(turn["axis"]):
            raise BrochureError(f"{where}: the axis of the turn is 0, 0, 0")

    def _content(self, item, where):
        """One line of content: a model, or an image laid in the scene."""
        if (item["model"] is None) == (item["image"] is None):
            raise BrochureError(f"{where}: write either a model or an image")
        self._turn(item["turn"], where)
        if item["image"] is not None:
            if item["size"] is None:
                raise BrochureError(f"{where}: an image needs its size in mm")
            self.path(item["image"], where, (".png", ".jpg", ".webp", ".svg"))
            # The name serves `moves` and `subject`, as the one of a part.
            item["name"] = item["name"] or Path(item["image"]).stem
            return
        if item["model"] not in self.models:
            raise BrochureError(f"{where}: no model {item['model']!r}. Known: {', '.join(self.models) or 'none'}")
        if item["cut"] and self.models[item["model"]]["file"].endswith(".glb"):
            raise BrochureError(f"{where}: a GLB model has no solid and cannot be cut")
        if item["cut"] and any(a >= b for a, b in zip(*item["cut"]["box"])):
            raise BrochureError(f"{where}: the first corner of the box must be the lowest one on the three axes")
        self._look_names(item["looks"], where)
        item["name"] = item["name"] or item["model"]

    def pictures(self, wanted=()):
        """Names of the scenes chosen by ``wanted``, patterns such as ``hero`` or ``board-*``; all of them without any."""
        # Each pattern on its own: with several, one that fits would hide the mistake in another.
        for pattern in wanted:
            if not any(matches([name], [pattern]) for name in self.scenes):
                raise BrochureError(f"no scene {pattern!r}. Known: {', '.join(self.scenes) or 'none'}")
        return [name for name in self.scenes if not wanted or matches([name], wanted)]
