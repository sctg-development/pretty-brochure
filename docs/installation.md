# Installation

| Program | Needed for | Found in the usual places, or by the variable |
|---|---|---|
| Python 3.11 or later, PyYAML | everything | |
| FreeCAD 1.0 or later, with numpy | `.FCStd` models | `FREECAD_PYTHON`: the **Python of FreeCAD**, not its window |
| Blender 5.2 | pictures | `BLENDER` |
| Chrome or Chromium | page, SVG images | `CHROME` |
| [jiami](https://github.com/sctg-development/jiami) 0.3 | sealed sources only | `JIAMI` |

Tried with the FreeCAD 26 application for macOS, Blender 5.2.2 and jiami 0.3.0. FreeCAD 1.0 and Linux are expected to work, **not tried**.
A variable that is set and wrong is an error: another program is never used in its place.

## Tests

```sh
python -m pytest -m "not programs"      # about one second
python -m pytest -m programs            # about 80 seconds: FreeCAD, Blender, Chromium
```

Tests whose program is missing are skipped: read the last line of the result before saying that everything passes.

## Time

| Work | Apple computer used for the development |
|---|---|
| Triangles of a model of 40 parts, then of 270 parts | 22 s, 75 s |
| One picture with `--draft` | 5 to 10 s |
| Again, nothing changed | 1 s |

Final quality has not been measured. Without a graphics processor, count much longer: the machines of GitHub have none.
