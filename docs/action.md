# GitHub action

```yaml
- uses: actions/checkout@v7
- uses: sctg-development/pretty-brochure@<commit>
  with: {source: ., pictures: doc/brochure, out: out}
```

Name a commit, not a branch: the brochure of a release must come out the same next year. Runners: Ubuntu 24.04, x64.

| Input | Default | Meaning |
|---|---|---|
| `source` | `.` | folder of `sctg-render.yaml` |
| `command` | `build` | `build`, or `render` for the pictures only |
| `pictures` | none | folder written before by `render`: `build` then installs neither FreeCAD nor Blender |
| `scenes` | all | names or patterns, for `render` |
| `out` | `brochure` | folder of the results |
| `draft` | `false` | small pictures |
| `blender`, `freecad` | 5.2.2, 2026.09.16 | versions; `freecad: ""` when all the models are GLB files |

## Two ways

**Pictures kept in git**, advised. One command makes them, on a computer with a graphics processor:

```sh
pretty-brochure render . -o doc/brochure        # one JPEG for each scene, and pictures.json
```

The workflow only prints: about one minute. `pictures.json` holds the fingerprint of the description of each scene, so a change of a camera, a material or an
image without a new picture is an error. **A change of a model is not seen**: FreeCAD writes another file each time. Make the pictures again after it.

**Pictures of another program**, for example a field of temperature: name the files in the page, write no scene, and give `pictures: .`.

**Pictures made by GitHub.** Its machines have no graphics processor: count ten to fifteen minutes for each picture. Share the scenes between several jobs, then
print. The models must exist before the action: build them in a job, and pass them as an artifact.

```yaml
jobs:
  pictures:
    strategy:
      matrix: {scenes: ["hero open", "panel*"]}
    runs-on: ubuntu-24.04
    steps:
      # ... checkout, models
      - uses: sctg-development/pretty-brochure@<commit>
        with: {command: render, scenes: "${{ matrix.scenes }}", out: pictures}
      - uses: actions/upload-artifact@v7
        with: {name: "pictures-${{ strategy.job-index }}", path: pictures/}
```

Each job writes a `pictures.json` with its own scenes. `pretty-brochure join` puts several folders together:

```sh
pretty-brochure join artifacts/pictures-* -o pictures
```

Artifacts of a **public** repository can be read by everybody: never put there a model, nor the picture of a product that is not public.
