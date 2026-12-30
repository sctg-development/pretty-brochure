# Architecture

```mermaid
flowchart LR
    S[source.py: folder, zip, jiami] --> P[project.py: checks] --> B[build.py]
    B --> F[freecad_export.py: triangles] --> R[blender_render.py: pictures] --> G[page.py: HTML, PDF]
    P --> G
```

| Module | Role |
|---|---|
| `project.py` | The format. Every mistake is found here, before a slow program starts. It is the only place of the defaults |
| `source.py`, `seal.py` | Opening and sealing |
| `programs.py` | Finds and starts the other programs, with a short environment |
| `engines/` | Two scripts that run inside FreeCAD and inside Blender. They cannot import each other nor the package, except `naming.py` |
| `build.py` | Order of the work, cache |
| `page.py` | Page, control, PDF |

## Choices

- **Blender, not FreeCAD, makes the pictures**: light, glass and brushed metal. FreeCAD only gives exact shapes, as triangles in millimetres with the true directions of
  the surfaces, so that a round part looks round.
- **One graphic job at a time**: it takes the whole graphics processor. FreeCAD uses one core for each model, so three run together.
- **The cache is named by contents**: file of the model, complete scene, scripts. It cannot be out of date. Delete it whenever you want.
- **Two formats of pictures**: Chromium keeps JPEG as it is in a PDF, but stores WebP about ten times larger. The PDF takes JPEG, the HTML takes WebP.

## Add a word to the format

1. `project.py`: its check and its default, in the table.
2. The engine that uses it.
3. One wrong value in `tests/test_project.py`.
4. [format.md](format.md) and the [skill](../.claude/skills/pretty-brochure/SKILL.md), in the same commit.
