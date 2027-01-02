# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Pretty-brochure: a product brochure, with realistic pictures of FreeCAD models, described by one file ``sctg-render.yaml``."""

__version__ = "0.1.0"


class BrochureError(Exception):
    """Something that the author of the brochure can correct. The message is shown alone, without the trace of the program."""
