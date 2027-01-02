# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""Order of the work: triangles from FreeCAD, pictures from Blender, then the page. A picture whose scene did not change is not made again."""
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import BrochureError, page
from .programs import find, run

# These two scripts are not imported: each one runs in the Python of FreeCAD or of Blender, which are not ours.
ENGINES = Path(__file__).resolve().parent / "engines"
# Beside the pictures that `render` writes: what they were made from, so that `build --pictures` can refuse an old one.
RECORD = "pictures.json"


def _hash(*things):
    """Name for the result made from ``things``: contents of files (Path) and plain values. Another content gives another name."""
    total = hashlib.sha256()
    for thing in things:
        data = thing.read_bytes() if isinstance(thing, Path) else json.dumps(thing, sort_keys=True).encode()
        # The length first: "ab" + "c" must not count as "a" + "bc".
        total.update(b"%d:" % len(data) + data)
    # Half of the digest is enough: a collision by chance between a few hundred files is out of the question.
    return total.hexdigest()[:32]


def join(folders, out):
    """Copy the pictures of several folders of ``render`` in ``out``, with one record. Returns their number."""
    out, record = Path(out), {"scenes": {}, "parts": {}}
    out.mkdir(parents=True, exist_ok=True)
    for folder in map(Path, folders):
        try:
            part = json.loads((folder / RECORD).read_text(encoding="utf-8"))
        except OSError as error:
            raise BrochureError(f"no {RECORD} in {folder}") from error
        for name in part["scenes"]:
            shutil.copyfile(folder / f"{name}.jpg", out / f"{name}.jpg")
        # For a name that is in several folders, the last folder wins, as for its picture above.
        for kind, facts in record.items():
            facts.update(part[kind])
    (out / RECORD).write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return len(record["scenes"])


class Builder:
    """One brochure being made. ``work``: folder of the results that are kept from one run to the next, in ``work/cache``."""

    def __init__(self, project, work, draft=False, say=print):
        """``draft``: small pictures. ``say``: receives one line for each step."""
        # The folder can be deleted at any time: everything in it can be made again.
        self.project, self.cache, self.draft, self.say = project, Path(work) / "cache", draft, say
        self.cache.mkdir(parents=True, exist_ok=True)

    def _mesh(self, model, item=None):
        """Triangles of a FreeCAD model, cut as ``item`` asks. Returns the path without suffix; does nothing when they are already there."""
        # Only what changes the triangles goes in the job: a new camera or a new material must not start FreeCAD again.
        facts = self.project.models[model]
        source = self.project.path(facts["file"], f"models.{model}")
        job = {"tolerance": facts["tolerance"]}
        # Without a cut, all the parts are exported, and Blender hides some: one export then serves several scenes.
        # With a cut, hidden parts are left out here, because cutting is what takes the time.
        if item and item["cut"]:
            job |= {k: item[k] for k in ("cut", "show", "hide")}
        target = self.cache / ("mesh-" + _hash(source, job, ENGINES / "freecad_export.py", ENGINES / "naming.py"))
        if not target.with_suffix(".json").exists():
            order = target.with_suffix(".job")
            order.write_text(json.dumps({**job, "file": str(source), "target": str(target)}), encoding="utf-8")
            run([find("FREECAD_PYTHON"), ENGINES / "freecad_export.py", order])
            order.unlink()
            # FreeCAD can stop without an error code: what counts is the file, which is written last.
            if not target.with_suffix(".json").exists():
                raise BrochureError(f"FreeCAD gave nothing for the model {model}")
            self.say(f"  model {model}")
        return target

    def parts(self, model):
        """Names of the parts of a FreeCAD model, a list for each part. Raises BrochureError for a GLB file, which is a single part."""
        if model not in self.project.models:
            raise BrochureError(f"no model {model!r}. Known: {', '.join(self.project.models) or 'none'}")
        # A GLB file has names inside, but they come from the program that wrote it and change with its version.
        if self.project.models[model]["file"].endswith(".glb"):
            raise BrochureError(f"{model} is a GLB model: it is one part, with the name of its line of content")
        return json.loads(self._mesh(model).with_suffix(".json").read_text(encoding="utf-8"))["parts"]

    def job(self, name):
        """Complete description of a picture for Blender, with the paths of its files, all of them ready."""
        # A copy of each line: the project must stay as the author wrote it, for the next scene.
        project, scene, content = self.project, self.project.scenes[name], []
        for item in scene["content"]:
            item = dict(item)
            if item["image"]:
                source = project.path(item["image"], name)
                if source.suffix == ".svg":
                    # Blender does not read an SVG as a picture.
                    drawn = self.cache / f"image-{_hash(source, item['size'])}.png"
                    if not drawn.exists():
                        page.to_png(source, drawn, item["size"])
                    source = drawn
                item["file"] = str(source)
            else:
                facts = project.models[item["model"]]
                item["kicad"], item["file"] = facts["kicad"], str(project.path(facts["file"], name))
                # The first rule that fits wins: those of the scene, placed first, are exceptions to those of the model.
                item["looks"] = item["looks"] + facts["looks"]
                if facts["file"].endswith(".FCStd"):
                    item["mesh"] = str(self._mesh(item["model"], item))
            content.append(item)
        # Only the materials in use: a change of another one must not make this picture again.
        used = {"plain"} | {rule["material"] for item in content for rule in item["looks"]}
        return {**scene, "content": content, "materials": {k: project.materials[k] for k in sorted(used)},
                "draft": self.draft, "quality": project.output["quality"]}

    def picture(self, name, job):
        """Make one picture. Returns its path without suffix. ``job``: from ``job``."""
        files = [Path(p) for item in job["content"] for p in ([item["file"]] if "mesh" not in item else [item["mesh"] + ".json"])]
        # The paths change with the temporary folder of a sealed source: contents and names of the triangles stand for them.
        # Goes through text on purpose: it is a complete copy, and the job itself keeps its paths.
        stable = json.loads(json.dumps(job))
        for item in stable["content"]:
            item.pop("file")
            item["mesh"] = Path(item.get("mesh", "")).name
        target = self.cache / ("picture-" + _hash(stable, *files, ENGINES / "blender_render.py", ENGINES / "naming.py"))
        if not target.with_suffix(".webp").exists():
            order = target.with_suffix(".job")
            order.write_text(json.dumps({**job, "target": str(target)}), encoding="utf-8")
            # Neither the settings nor the modules of the user: a picture must not depend on the computer.
            run([find("BLENDER"), "-b", "--factory-startup", "--offline-mode", "--python-exit-code", "1", "-P", ENGINES / "blender_render.py",
                 "--", order], 4 * 3600)
            order.unlink()
            if not target.with_suffix(".webp").exists():
                raise BrochureError(f"Blender gave nothing for the scene {name}")
            self.say(f"  picture {name}")
        return target

    def sketch(self, name):
        """Fingerprint of the description of a scene: its words, its materials, its images. The same on every computer.

        The models are NOT in it: FreeCAD writes another file at each build, even when no shape changed.
        """
        project, scene = self.project, self.project.scenes[name]
        # With the rules of the model, as in `job`: another colour there makes the picture old as well.
        items = [{**item, "looks": item["looks"] + (project.models[item["model"]]["looks"] if item["model"] else [])} for item in scene["content"]]
        used = {rule["material"] for item in items for rule in item["looks"]}
        images = [project.path(item["image"], name) for item in items if item["image"]]
        return _hash({**scene, "content": items}, {k: project.materials[k] for k in used}, *images)

    def counts(self):
        """Number of parts of the models that the page names, ``{model: count}``."""
        project, counts = self.project, {}
        # Only the models whose count is written in the page: to count one, its triangles are needed, so FreeCAD may
        # start.
        used = {m[1] for m in page.WORD.findall(project.page()) if m[0] == "parts"} if project.template else set()
        for model in sorted(used & set(project.models)):
            # A GLB file is one part for this program: a count of 1 would be false in a brochure, so the word stays unknown.
            if project.models[model]["file"].endswith(".FCStd"):
                counts[model] = json.loads(self._mesh(model).with_suffix(".json").read_text(encoding="utf-8"))["count"]
        return counts

    def render(self, names, out):
        """Make pictures and copy them in the folder ``out``, with their record. The other pictures of this folder stay."""
        out = Path(out)
        # Before the pictures: a mistake in the page must not be found an hour later.
        counts, made = self.counts(), self.pictures(names)
        out.mkdir(parents=True, exist_ok=True)
        path = out / RECORD
        record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"scenes": {}, "parts": {}}
        for name, picture in made.items():
            # JPEG and not WebP: every program shows it, and the PDF keeps it as it is.
            (out / f"{name}.jpg").write_bytes(picture.with_suffix(".jpg").read_bytes())
            record["scenes"][name] = {"sketch": self.sketch(name), "draft": self.draft}
        # For `ready`, which works without FreeCAD and cannot count.
        record["parts"].update(counts)
        path.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    def ready(self, folder):
        """Pictures made before by ``render``, as ``({scene: path}, counts)``. Raises BrochureError for a missing, old or small one."""
        folder = Path(folder)
        path = folder / RECORD
        # A page whose pictures were all made by another program has no scene, so nothing to compare.
        if not self.project.scenes:
            return {}, {}
        if not path.exists():
            raise BrochureError(f"no {RECORD} in {folder}: make the pictures with the command render")
        record, wrong = json.loads(path.read_text(encoding="utf-8")), []
        for name in self.project.scenes:
            facts = record["scenes"].get(name)
            if not facts or not (folder / f"{name}.jpg").exists():
                wrong.append(f"{name}: missing")
            elif facts["sketch"] != self.sketch(name):
                wrong.append(f"{name}: its description has changed")
            # A small picture in a printed brochure would only be seen by the customer.
            elif facts["draft"] and not self.draft:
                wrong.append(f"{name}: draft")
        if wrong:
            raise BrochureError("pictures to make again: " + ", ".join(wrong))
        return {name: folder / f"{name}.jpg" for name in self.project.scenes}, record["parts"]

    def pictures(self, names):
        """Make several pictures. Returns ``{name: path without suffix}``."""
        # FreeCAD first, three at once: it is limited by one processor core each. Blender then takes the whole machine for one picture.
        # A thread is enough: it only waits for another program.
        with ThreadPoolExecutor(3) as pool:
            # The same triangles serve several scenes: each different one is asked for once, or two programs would write the same file.
            wanted = {}
            for name in names:
                for item in self.project.scenes[name]["content"]:
                    if item["model"] and self.project.models[item["model"]]["file"].endswith(".FCStd"):
                        # The same choice as in `_mesh`: without a cut, hidden parts change nothing, so they are not
                        # in the key.
                        key = json.dumps([item["model"], item["cut"] and [item["cut"], item["show"], item["hide"]]])
                        wanted[key] = (item["model"], item)
            list(pool.map(lambda pair: self._mesh(*pair), wanted.values()))
        return {name: self.picture(name, self.job(name)) for name in names}

    def brochure(self, out, ready=None):
        """Make the PDF and the HTML in the folder ``out``. Returns their paths. Nothing is written there before both are complete.

        ``ready``: folder of pictures made before by ``render``. Neither FreeCAD nor Blender is needed then.
        """
        project, out = self.project, Path(out)
        if ready:
            pictures, counts = self.ready(ready)
            made = {"html": pictures, "print": pictures}
        else:
            # All the scenes, even one that the page does not use: a forgotten picture is seen in the results of `render`.
            counts, pictures = self.counts(), self.pictures(list(project.scenes))
            made = {kind: {n: p.with_suffix(suffix) for n, p in pictures.items()} for kind, suffix in (("html", ".webp"), ("print", ".jpg"))}
        results = []
        # Two versions of one page: WebP is half as large in HTML, but Chromium stores it very large in a PDF.
        for kind in ("html", "print"):
            text = page.single(project, project.values, made[kind], counts)
            source = self.cache / f"page-{kind}.html"
            source.write_text(text, encoding="utf-8")
            results.append(source)
        # Only the page to print: a screen has no sheet over which a text could go.
        page.control(results[1], project.output["page"])
        printed = self.cache / "page.pdf"
        # An old PDF would hide a browser that prints nothing.
        printed.unlink(missing_ok=True)
        page.to_pdf(results[1], printed)
        # Only now: a failure above leaves the last good brochure in place.
        out.mkdir(parents=True, exist_ok=True)
        targets = [out / f"{project.output['name']}{suffix}" for suffix in (".pdf", ".html")]
        for source, target in zip((printed, results[0]), targets):
            shutil.copyfile(source, target)
        return targets
