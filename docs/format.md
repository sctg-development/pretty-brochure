# Format of `sctg-render.yaml`

Millimetres and degrees. z points upwards, and the **front looks towards -y**. An unknown word is an error. Files are given from the folder of the
description and cannot be outside of it. Complete example: [examples/demo](../examples/demo/sctg-render.yaml).

```yaml
version: 1
template: brochure.html         # see template.md. Not needed when only the command `render` is used
values: {product: Lumen 1}      # {{product}} in the page
models: {}
materials: {}
scenes: {}
output: {name: brochure, page: [297, 210], quality: 90}   # name of the results, paper in mm, quality of the pictures
```

## Names of the parts

`parts`, `show`, `hide`, `except` and `subject` are lists of patterns: `*` stands for any letters, `?` for one. Capitals count.
`pretty-brochure parts` prints one part on each line, with all its names: any of them can be used. `Panel/*` takes a whole group.
**In a list of rules, the first one that fits a part wins**: exceptions first, `"*"` last. Always put a pattern with a star in quotes.

## models

| Word | Default | Meaning |
|---|---|---|
| `file` | needed | `.FCStd` or `.glb`. Only what is visible in FreeCAD is taken |
| `looks` | none | rules `{parts, material}`. A part without rule is `plain` |
| `tolerance` | 0.05 | distance in mm between a triangle and the real surface. Smaller for a close-up, larger for a cabinet |
| `kicad` | false | corrects the colours of a GLB file written by KiCad 10 |

A GLB model keeps its own materials, is one single part, and cannot be cut.

## materials

`{like, colour, metal, rough, coat, clear, glow, grain, relief}`. `like` starts from a ready material, or from one written **above**.

| Word | Values | Meaning |
|---|---|---|
| `colour` | 3 numbers, 0 to 1 | red, green, blue, **linear**: darker than on a screen. The middle grey of a screen is 0.21 |
| `metal`, `rough`, `coat`, `clear` | 0 to 1 | metal; mat; varnish; transparent |
| `glow` | 3 numbers, 0 to 100 | light that the material gives |
| `grain`, `relief` | mm, 0 to 1 | size and strength of a rough surface |

Ready: `plain`, `white_plastic`, `grey_plastic`, `black_plastic`, `rubber`, `steel`, `satin_steel`, `aluminium`, `black_aluminium`, `brass`, `copper`,
`painted`, `ceramic`, `cement`, `paper`, `glass`, `acrylic`, `hot_wire`. They are chosen by eye.

## scenes

| Word | Default | Meaning |
|---|---|---|
| `content` | needed | list of models and images, below |
| `camera` | below | |
| `studio` | below | |
| `size` | [2160, 1350] | points, width and height |
| `moves` | none | rules `{parts, by: [x, y, z], turn}`, for an exploded view. The turn comes before the move |

### content: a model

| Word | Default | Meaning |
|---|---|---|
| `model` | needed | name in `models` |
| `name` | that of the model | used by `moves` and `subject` for a GLB |
| `show`, `hide` | everything, nothing | |
| `looks` | none | exceptions for this scene, read before those of the model |
| `cut` | none | `{box: [[x, y, z], [x, y, z]], except: [...]}`: what is inside the box is **taken away**, lowest corner first |
| `at`, `turn` | [0, 0, 0], none | place, after the turn |

`turn` is `{axis: [x, y, z], degrees, through: [x, y, z]}`.

### content: an image

For the print of a panel or the page of a display: PNG, JPEG, WebP or SVG.

| Word | Default | Meaning |
|---|---|---|
| `image`, `size` | needed | file; width and height in mm |
| `at` | [0, 0, 0] | middle of the image. Leave 0.05 mm in front of the surface: at the same place, both are mixed |
| `facing` | front | `front`, `back`, `left`, `right`, `top`, `bottom` |
| `glow` | 0 | 1 or 2 for a lit display |
| `name`, `turn` | file without suffix, none | |

### camera

| Word | Default | Meaning |
|---|---|---|
| `turn`, `tilt` | 25, 15 | around the object from the front, positive to its right (+x); above the ground |
| `zoom` | 0.92 | share of the picture that the object fills. The distance follows the size of the object |
| `subject` | everything | parts that are framed |
| `offset` | [0, 0] | moves the object in the picture, in shares of its width and height. Makes room for a title |
| `shift` | [0, 0, 0] | moves the point that is looked at |
| `angle` | 22 | height of the view. Small: flat, as from far |
| `blur` | 0 | opening of the lens, in mm. 0: sharp everywhere |

### studio

| Word | Default | Meaning |
|---|---|---|
| `mood` | light | `light`, `dark`, `warm`, `blue` |
| `power` | 1 | strength of the lamps |
| `exposure` | 0 | whole picture, in steps of a camera: +1 is twice the light |
| `floor` | true | false for an exploded view, whose parts float |
