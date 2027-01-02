# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Choice of parts by name. Shared by the Python of FreeCAD and the one of Blender: only the standard library is allowed here."""
from fnmatch import fnmatchcase


def matches(names, patterns):
    """True when one of the ``names`` of a part fits one of the ``patterns``, such as ``Door*``. Capitals count: "door" is not "Door".

    A part has several names in FreeCAD: internal name, label, and those of the original when it is a link. The author may use any of them.
    """
    return any(fnmatchcase(name, pattern) for pattern in patterns for name in names)


def first(names, rules, default=None):
    """First rule whose ``parts`` fit the ``names``. The order written by the author decides, so an exception goes above the general case."""
    return next((rule for rule in rules if matches(names, rule["parts"])), default)
