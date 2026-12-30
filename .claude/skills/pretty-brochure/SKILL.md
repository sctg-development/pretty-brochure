---
name: pretty-brochure
description: Make or change a product brochure (PDF and single-file HTML) with realistic Blender pictures of a FreeCAD or KiCad model, described by one sctg-render.yaml, with the pretty-brochure command. Use this skill whenever the user asks for a brochure, a product sheet, a realistic picture, a cut view or an exploded view of a FreeCAD model, mentions sctg-render.yaml, or wants to build a public brochure from encrypted (jiami) models, even if they do not name the tool.
---

# pretty-brochure

`sctg-render.yaml` + a page + models → pictures → one PDF and one HTML. **You write a description, never a rendering script.** If the format cannot
express something, say so and propose a ready image in the page; do not write Blender code beside it.

Manual, from the root of the repository of the tool: `docs/format.md` (every word, read it before writing a scene), `docs/template.md`,
`docs/security.md`, `docs/installation.md`. Model to copy: `examples/demo/`.

## Order of the work

1. `pretty-brochure --version`. Missing: `docs/installation.md`; ask before installing anything.
2. Create the folder with `sctg-render.yaml`, holding `version`, `template` and `models` only. Copy the models in it: nothing outside of the folder is read.
3. `pretty-brochure parts FOLDER --model NAME`. **Write the patterns from this list, never from memory.**
4. Write `looks`, then one scene. `pretty-brochure check FOLDER` after each change: one second.
5. `pretty-brochure render FOLDER --draft --scene NAME -o OUT`, then **open the picture and look at it**. Correct, repeat.
   To print in a GitHub workflow: keep the final pictures in git, `render FOLDER -o doc/brochure`, then the action of `docs/action.md`.
6. Write the page, then `build --draft`. Rasterize the PDF and look at every page.
7. `build` without `--draft` last, in the background: it is much slower. Look again.

## Rules that are easy to miss

- z is up, the front looks towards **-y**. `camera.turn: 0` is the front; positive goes to its right (+x).
- First rule that fits wins: exceptions first, `"*"` last. Quote every pattern that has a star, YAML fails without it.
- `cut.box` is what is **taken away**. For a front half: y from far below the model up to 0. Put wires, probes and glass in `except` when they should stay whole.
- Colours are linear: a colour picked on a screen looks pale. Convert it: `((c + 0.055) / 1.055) ** 2.4` for each c above 0.04.
- An image laid on a surface needs 0.05 mm in front of it.
- Exploded view: `floor: false`, and give the same move to an image and to the part that carries it.
- `url()` in a style is counted from the folder of the page.
- Numbers of parts: `{{parts:model}}`, never typed.

| Seen in the picture | Change |
|---|---|
| Too dark on `dark` or `blue` | `studio.power: 1.5` to 3, then `exposure` |
| Mirror metal, all black or all white | another `turn`, or `rough` 0.35 |
| Object hidden by the title | `camera.offset: [0.2, 0]` |
| One small part wanted | `camera.subject` |
| Round part with flat faces | `tolerance: 0.01` for this model |
| "no part is shown", "no part is named" | wrong pattern: step 3 again |
| "pages too full" | shorten the text or make an image smaller, never hide it by a style |

## Honesty

A picture made from a model is not a photograph: say so in the page. Do not write a value, a certificate or a performance that is not in a document of the product; say
which are calculated. A prototype is called a prototype.

## Sealed sources

- **Never open, print, copy or commit a private key.** Give its path with `-i`; do not put the key on a command line.
- `pretty-brochure seal FOLDER -R PUBLIC_KEYS -i PRIVATE_KEY -o OUT`. For the first sealing, show the user the list of files and of readers. Never delete the originals.
- Do not give `--cache` with a sealed source, and never publish a cache or a decrypted file: they hold the shapes.
- Ask before any commit, push or publication, and before showing the inside of a product in a public brochure. What is published cannot be taken back.

## Finish

Say which pictures and pages were looked at, whether they were drafts, and which tests were skipped. When you change the tool itself: `docs/architecture.md`, then
`python -m pytest`, all of them.
