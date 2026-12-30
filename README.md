# pretty-brochure

Makes a product brochure, one PDF and one HTML page, with realistic pictures of a FreeCAD model. One file, `sctg-render.yaml`, describes the
materials, the cameras, the cuts and the exploded views. No code to write.

The source may be a folder, a zip, or images encrypted with [jiami](docs/security.md): a public repository can then build a public brochure from
models that nobody else can read.

```sh
pip install -e .                                        # FreeCAD, Blender and a Chromium: see docs/installation.md
pretty-brochure build examples/demo --draft -o out      # small pictures, about one minute the first time
pretty-brochure build examples/demo -o out              # final quality
```

| Command | Use |
|---|---|
| `check SOURCE` | Read the description and look for its files. Needs no other program |
| `parts SOURCE --model NAME` | Names of the parts of a model, to write the rules |
| `render SOURCE --draft --scene NAME` | One picture, to place a camera |
| `build SOURCE` | The PDF and the HTML |
| `build SOURCE --pictures DIR` | The same from pictures made before by `render -o DIR`: one minute, needs a Chromium only |
| `join DIR ... -o OUT` | Put together the pictures of several `render` |
| `seal FOLDER -R PUBLIC_KEYS -i PRIVATE_KEY -o OUT` | Encrypt the source |

`SOURCE` is a folder, a zip, or jiami images. Manual: [docs](docs/README.md). Agents: [skill](.claude/skills/pretty-brochure/SKILL.md).

## State

First version, used on macOS with an Apple processor, and on Linux by its [GitHub action](docs/action.md). What is missing: [roadmap](docs/roadmap.md).

## Licence

[MIT](LICENSE), Copyright (c) 2026 SCTG Development - Ronan Le Meillat.
