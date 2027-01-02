# Copyright (c) 2026 SCTG Development - Ronan Le Meillat
# SPDX-License-Identifier: MIT
"""One picture, made by Blender (Cycles) from a job written by ``build.py``:

    blender -b --factory-startup --offline-mode --python-exit-code 1 -P blender_render.py -- <job.json>

Written for Blender 5.2 LTS. The job holds a scene of ``sctg-render.yaml``, complete with its defaults, and the paths of the triangles, of the GLB
files and of the images. Lengths are in millimetres there, in metres in Blender, whose lamps and lenses are made for real sizes. z points upwards.
Blender has its own Python: this program cannot import FreeCAD. The materials and the lamps are chosen by eye. They are not measured values.
"""
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import glb_merge  # noqa: E402
from naming import first, matches  # noqa: E402

MM = 0.001
# Moods of the studio. "lamps": colours and strengths of the box above, of the one on the left, and of the narrow one on the right, which draws
# the edge. "room": light of the walls. "back": colours behind the object, at the top and at the bottom of the picture. "ground": colour, roughness.
# Same names as STUDIOS in project.py. A test compares them.
STUDIOS = {
    "light": {"lamps": ((3.4, 3.4, 3.5), (2.6, 2.5, 2.34), (2.9, 3.16, 3.4)), "room": (0.55, 0.56, 0.58), "exposure": 0.05,
              "back": ((0.80, 0.82, 0.85), (0.97, 0.98, 1.0)), "ground": ((0.80, 0.81, 0.83), 0.45)},
    "dark": {"lamps": ((2.72, 2.72, 2.8), (2.08, 2.0, 1.87), (5.16, 5.58, 6.0)), "room": (0.05, 0.055, 0.065), "exposure": 0.0,
             "back": ((0.010, 0.012, 0.018), (0.045, 0.050, 0.062)), "ground": ((0.03, 0.032, 0.038), 0.32)},
    "warm": {"lamps": ((3.4, 3.2, 2.9), (2.9, 2.5, 2.0), (3.3, 3.1, 2.8)), "room": (0.50, 0.46, 0.41), "exposure": 0.05,
             "back": ((0.72, 0.65, 0.56), (0.93, 0.88, 0.80)), "ground": ((0.76, 0.70, 0.61), 0.5)},
    "blue": {"lamps": ((2.6, 2.8, 3.2), (1.9, 2.1, 2.5), (4.4, 5.2, 6.4)), "room": (0.03, 0.05, 0.09), "exposure": 0.0,
             "back": ((0.006, 0.016, 0.045), (0.022, 0.060, 0.140)), "ground": ((0.012, 0.030, 0.070), 0.30)},
}
# Direction that an image looks at, then the one of its right side, for somebody who looks at it.
FACING = {"front": ((0, -1, 0), (1, 0, 0)), "back": ((0, 1, 0), (-1, 0, 0)), "left": ((-1, 0, 0), (0, -1, 0)), "right": ((1, 0, 0), (0, 1, 0)),
          "top": ((0, 0, 1), (1, 0, 0)), "bottom": ((0, 0, -1), (1, 0, 0))}


# --- Materials -----------------------------------------------------------------------------------------------------------------------
def material(name, look):
    """New material from a look of ``project.MATERIALS``: linear colours, values from 0 to 1."""
    made = bpy.data.materials.new(name)
    made.use_nodes = True
    nodes, links = made.node_tree.nodes, made.node_tree.links
    # The usual surface of Blender: every new material has it.
    base = nodes["Principled BSDF"]
    base.inputs["Base Color"].default_value = (*look["colour"], 1)
    # Refraction: 1.49 is acrylic, near enough to glass; 1.45 suits plastics.
    for key, value in (("Metallic", look["metal"]), ("Roughness", look["rough"]), ("Coat Weight", look["coat"]),
                       ("Transmission Weight", look["clear"]), ("IOR", 1.49 if look["clear"] else 1.45)):
        base.inputs[key].default_value = value
    if max(look["glow"]) > 0:
        base.inputs["Emission Color"].default_value = (*look["glow"], 1)
        # A little darker where the surface turns away: with the same light everywhere, a round wire would look like a flat ribbon.
        side, ramp = nodes.new("ShaderNodeLayerWeight"), nodes.new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 1.15, 0.25
        side.inputs["Blend"].default_value = 0.4
        links.new(side.outputs["Facing"], ramp.inputs["Value"])
        links.new(ramp.outputs["Result"], base.inputs["Emission Strength"])
    if look["grain"]:
        # Only the reflections change: real relief of this size would need too many triangles.
        place, noise, bump = (nodes.new(f"ShaderNode{n}") for n in ("TexCoord", "TexNoise", "Bump"))
        noise.inputs["Scale"].default_value = 1 / (look["grain"] * MM)
        # Smaller grains on the large ones: a single size looks like waves.
        noise.inputs["Detail"].default_value = 3
        bump.inputs["Strength"].default_value = min(1, 4 * look["relief"])
        bump.inputs["Distance"].default_value = look["grain"] * MM * 0.3
        links.new(place.outputs["Object"], noise.inputs["Vector"])
        links.new(noise.outputs[0], bump.inputs["Height"])
        links.new(bump.outputs[0], base.inputs["Normal"])
    if look["clear"]:
        # A shadow ray crosses a simple transparent surface. Without this path, everything behind a window would be in the dark: real spots of
        # light through glass would need hours.
        light, see, mix = (nodes.new(f"ShaderNode{n}") for n in ("LightPath", "BsdfTransparent", "MixShader"))
        see.inputs[0].default_value = (0.95, 0.96, 0.96, 1)
        links.new(light.outputs["Is Shadow Ray"], mix.inputs[0])
        links.new(base.outputs[0], mix.inputs[1])
        links.new(see.outputs[0], mix.inputs[2])
        links.new(mix.outputs[0], nodes["Material Output"].inputs[0])
    return made


def finish(made):
    """Corrects a material of a GLB file written by KiCad 10, which has two faults.

    The layers of the board have colours as on a screen where the format wants linear ones: the green would be pale. The components have no
    material at all, and the format then says "rough metal", even for a plastic: their colour decides, by limits found on two real boards.
    """
    base = made.node_tree.nodes.get("Principled BSDF") if made.node_tree else None
    if base is None:
        return
    colour, metal, rough = (base.inputs[k] for k in ("Base Color", "Metallic", "Roughness"))
    r, g, b, alpha = colour.default_value
    # Only the layers of the board, copper included, have a roughness of their own.
    if rough.default_value < 0.99:
        colour.default_value = (*(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)), alpha)
        return
    grey = max(r, g, b) - min(r, g, b) < 0.13 and 0.4 < max(r, g, b) < 0.75
    gold = r > 0.6 and g > 0.38 and b < 0.25
    metal.default_value, rough.default_value = (1, 0.26) if grey or gold else (0, 0.42)


# --- Content -------------------------------------------------------------------------------------------------------------------------
def turning(turn):
    """Matrix of a turn ``{axis, degrees, through}``. Positive: anticlockwise for somebody whom the axis points at. None: no turn."""
    if not turn:
        return Matrix()
    through = Vector(turn["through"]) * MM
    # Read from right to left: bring the axis to the origin, turn, bring it back.
    return Matrix.Translation(through) @ Matrix.Rotation(math.radians(turn["degrees"]), 4, Vector(turn["axis"])) @ Matrix.Translation(-through)


def place(item):
    """Matrix of one line of content: its turn first, then its place ``at``."""
    return Matrix.Translation(Vector(item["at"]) * MM) @ turning(item["turn"])


def link(name, data):
    """New object in the scene."""
    made = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(made)
    return made


def triangles(item, materials):
    """Parts of a FreeCAD model, as ``[(names, object)]``. The rules of the scene come before those of the model."""
    arrays, made = np.load(item["mesh"] + ".npz"), []
    # The names are in a readable file, the triangles in a binary one: the second has millions of numbers.
    for number, names in enumerate(json.loads(Path(item["mesh"] + ".json").read_text(encoding="utf-8"))["parts"]):
        if not matches(names, item["show"]) or matches(names, item["hide"]):
            continue
        # One object for each part, and not one for the whole model: each can move, and has its material.
        corners, count = arrays[f"p{number}"] * MM, len(arrays[f"p{number}"])
        mesh = bpy.data.meshes.new(names[0])
        # Each triangle has its own three corners. Written by whole tables: a loop in Python would need minutes.
        mesh.vertices.add(3 * count)
        mesh.vertices.foreach_set("co", corners.astype("f4").ravel())
        mesh.loops.add(3 * count)
        mesh.loops.foreach_set("vertex_index", np.arange(3 * count, dtype="i4"))
        mesh.polygons.add(count)
        mesh.polygons.foreach_set("loop_start", np.arange(0, 3 * count, 3, dtype="i4"))
        mesh.materials.append(materials[first(names, item["looks"], {"material": "plain"})["material"]])
        # In this order: the update would erase the directions given just after.
        mesh.update()
        mesh.normals_split_custom_set(arrays[f"n{number}"].reshape(-1, 3))
        made.append((names, link(names[0], mesh)))
    return made


def glb(item):
    """A GLB file, as one part that has the name of its line of content. Its own materials are kept."""
    # The import does not say what it has created: the new objects are found by comparison.
    known, before = set(bpy.data.objects), set(bpy.data.materials)
    with tempfile.TemporaryDirectory() as folder:
        joined = Path(folder) / "joined.glb"
        # A board of KiCad has tens of thousands of objects, and Blender needs minutes to make them: they are joined by material before.
        bpy.ops.import_scene.gltf(filepath=str(joined) if glb_merge.merge(Path(item["file"]), joined) else item["file"])
    new = [o for o in bpy.data.objects if o not in known]
    if not any(o.type == "MESH" for o in new):
        raise RuntimeError(f"nothing to show in {item['name']}")
    if item["kicad"]:
        for made in set(bpy.data.materials) - before:
            finish(made)
    # An empty object that carries all the pieces: a board moves as one part.
    holder = link(item["name"], None)
    for piece in new:
        if piece.parent is None:
            piece.parent = holder
    return [([item["name"], item["model"]], holder)]


def image(item):
    """Flat picture laid in the scene, such as the print of a panel or the page of a display. ``glow``: it gives light, as a lit display does."""
    # Drawn flat around its middle, then turned: `at` is therefore the middle of the image.
    width, height = item["size"]
    mesh = bpy.data.meshes.new(item["name"])
    mesh.from_pydata([(x * width * MM / 2, y * height * MM / 2, 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [], [(0, 1, 2, 3)])
    # Corners of the picture, in the order of those of the rectangle: from the lower left one, anticlockwise.
    layer = mesh.uv_layers.new()
    for loop, uv in zip(layer.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = uv
    made = bpy.data.materials.new(item["name"])
    made.use_nodes = True
    nodes, links = made.node_tree.nodes, made.node_tree.links
    base, source = nodes["Principled BSDF"], nodes.new("ShaderNodeTexImage")
    source.image = bpy.data.images.load(item["file"])
    links.new(source.outputs["Color"], base.inputs["Base Color"])
    links.new(source.outputs["Alpha"], base.inputs["Alpha"])
    base.inputs["Roughness"].default_value = 0.45
    if item["glow"]:
        links.new(source.outputs["Color"], base.inputs["Emission Color"])
        base.inputs["Emission Strength"].default_value = item["glow"]
    mesh.materials.append(made)
    out, right = (Vector(v) for v in FACING[item["facing"]])
    item_ = link(item["name"], mesh)
    item_.matrix_world = Matrix((right, out.cross(right), out)).transposed().to_4x4()
    return [([item["name"]], item_)]


def build(job):
    """Everything that the scene shows, at its place, as ``[(names, object)]``."""
    materials = {name: material(name, look) for name, look in job["materials"].items()}
    everything = []
    for item in job["content"]:
        made = image(item) if item["image"] else triangles(item, materials) if "mesh" in item else glb(item)
        # An empty line of content is always a mistake in a pattern.
        if not made:
            raise RuntimeError(f"{item['name']}: no part is shown, see 'show' and 'hide'")
        for _, piece in made:
            piece.matrix_world = place(item) @ piece.matrix_world
        everything += made
    for rule in job["moves"]:
        # A name with a typing mistake must not give a picture that looks right.
        if not any(matches(names, rule["parts"]) for names, _ in everything):
            raise RuntimeError(f"moves: no part is named {', '.join(rule['parts'])}")
    for names, piece in everything:
        # One rule at most for each part, the first that fits, as for the materials.
        rule = first(names, job["moves"])
        if rule:
            piece.matrix_world = Matrix.Translation(Vector(rule["by"]) * MM) @ turning(rule["turn"]) @ piece.matrix_world
    # Calculates the places of the pieces of the GLB files, which follow their holder.
    bpy.context.view_layer.update()
    return everything


# --- Camera and studio ---------------------------------------------------------------------------------------------------------------
def points(piece):
    """Corners ``(n, 3)`` of an object and of everything under it, in metres, in the scene. About 20 000 for each mesh: enough for an outline."""
    found = [np.zeros((0, 3))]
    for item in (piece, *piece.children_recursive):
        if item.type == "MESH":
            table = np.empty(3 * len(item.data.vertices), dtype="f4")
            item.data.vertices.foreach_get("co", table)
            table = table.reshape(-1, 3)[::1 + len(item.data.vertices) // 20000]
            matrix = np.array(item.matrix_world)
            found.append(table @ matrix[:3, :3].T + matrix[:3, 3])
    return np.concatenate(found)


def camera(entry, spots, size):
    """Aim at the middle of ``spots``, from the distance where they fill the share ``zoom`` of the picture.

    ``turn``: degrees around the upright axis from the front (-y); ``tilt``: degrees above the ground; ``angle``: height of the view.
    The distance follows the size of the object, so that a part that grows stays in the picture.
    Returns what the studio needs: middle, size, direction of the camera and of its right side, all in metres.
    """
    a, b = math.radians(entry["turn"]), math.radians(entry["tilt"])
    # Three directions of the camera: towards it, its right, its top.
    way = np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])
    right = np.array([math.cos(a), math.sin(a), 0])
    up = np.cross(way, right)
    low, high = spots.min(0), spots.max(0)
    tall = math.tan(math.radians(entry["angle"] / 2))
    wide = tall * size[0] / size[1]
    x, y, z = spots @ right, spots @ up, spots @ way
    # Two sides of the picture touch the object: middle and distance follow from the farthest corners on each side.
    # The nearest corners look larger, so a sphere around the object would leave too much empty room.
    ahead = [((x + wide * z).max(), (-x + wide * z).max(), wide), ((y + tall * z).max(), (-y + tall * z).max(), tall)]
    depth = (low + high) @ way / 2
    # The margin of ``zoom`` only changes the way to the middle of the object, not the place of the middle itself.
    distance = (max((one + other) / (2 * k) for one, other, k in ahead) - depth) / entry["zoom"]
    middle = right * (ahead[0][0] - ahead[0][1]) / 2 + up * (ahead[1][0] - ahead[1][1]) / 2 + way * depth + np.array(entry["shift"]) * MM
    data = bpy.data.cameras.new("camera")
    # The height rules: a wider picture then shows more on both sides, without moving away.
    data.sensor_fit, data.angle_y = "VERTICAL", math.radians(entry["angle"])
    # `offset` moves the object in the picture without turning the camera, for a page that needs room for a title. Blender counts in shares of
    # the larger side, and moves the lens: the object goes the other way.
    data.shift_x, data.shift_y = -entry["offset"][0] * size[0] / max(size), -entry["offset"][1] * size[1] / max(size)
    # The usual limit of 0.1 m would cut a close-up, and the one of 1 km is always enough.
    data.clip_start = max(1e-4, distance * 0.02)
    if entry["blur"]:
        data.dof.use_dof, data.dof.focus_distance = True, distance
        # Blender asks for the number engraved on real lenses: focal length divided by the diameter.
        data.dof.aperture_fstop = data.lens / (2 * entry["blur"])
    item = link("camera", data)
    eye = Vector(middle + way * distance)
    item.location, item.rotation_euler = eye, (Vector(middle) - eye).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = item
    return middle, float(np.linalg.norm(high - low)), way, right


def lamp(centre, aim, wide, high, light):
    """Soft box at ``centre`` that looks at ``aim``. ``light``: brightness of its surface. The camera does not see it, the reflections do."""
    data = bpy.data.lights.new("lamp", "AREA")
    # The shape of the lamp is seen in every shiny edge: a rectangle looks like the window of a studio.
    data.shape, data.size, data.size_y = "RECTANGLE", wide, high
    strength = max(light)
    # Blender wants the power of the whole lamp. A mat surface of brightness 1 gives pi watts per square metre.
    data.color, data.energy = [v / strength for v in light], strength * math.pi * wide * high
    item = link("lamp", data)
    item.location, item.rotation_euler = centre, (Vector(aim) - Vector(centre)).to_track_quat("-Z", "Y").to_euler()
    item.visible_camera = False


def studio(entry, view, lowest):
    """Three soft boxes around the camera, as a photographer places them, a background, and a floor without horizon.

    The lamps follow the camera and the size of the subject, so that all the pictures of a brochure have the same light.
    ``lowest``: height of the lowest point of the scene, in metres.
    """
    mood, (middle, size, way, right) = STUDIOS[entry["mood"]], view
    flat = np.array([way[0], way[1], 0]) / math.hypot(way[0], way[1])
    top = np.array([0, 0, 1.0])
    # Large one above, a little behind: it draws the upper edges. Then the left one and the narrow right one. Distances in sizes of the subject.
    for spot, wide, high, light in ((top * 1.5 - flat * 0.35, 1.7, 1.2, mood["lamps"][0]),
                                    (-right * 1.5 + flat * 0.7 + top * 0.55, 0.9, 1.4, mood["lamps"][1]),
                                    (right * 1.6 + flat * 0.1 + top * 0.5, 0.35, 1.5, mood["lamps"][2])):
        if entry["power"]:
            lamp(middle + spot * size, middle, wide * size, high * size, [v * entry["power"] for v in light])
    background(mood)
    if entry["floor"]:
        floor(mood["ground"], (middle[0], middle[1], lowest - 0.05 * MM), 2.2 * size)


def background(mood):
    """Two backgrounds: ``back`` for the camera, ``room`` for the light and the reflections: one can change without the other."""
    world = bpy.data.worlds.new("studio")
    bpy.context.scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    path, spot, split, ramp, choose = (nodes.new(f"ShaderNode{n}") for n in ("LightPath", "TexCoord", "SeparateXYZ", "Mix", "Mix"))
    ramp.data_type = choose.data_type = "RGBA"
    links.new(spot.outputs["Window"], split.inputs[0])
    links.new(split.outputs["Y"], ramp.inputs[0])
    # The sockets of this node have the same names for numbers and for colours: only their places tell them apart.
    ramp.inputs[6].default_value, ramp.inputs[7].default_value = (*mood["back"][1], 1), (*mood["back"][0], 1)
    links.new(path.outputs["Is Camera Ray"], choose.inputs[0])
    choose.inputs[6].default_value = (*mood["room"], 1)
    links.new(ramp.outputs[2], choose.inputs[7])
    links.new(choose.outputs[2], nodes["Background"].inputs[0])


def floor(ground, middle, reach):
    """Ground that melts into the background at the distance ``reach`` from ``middle``, in metres: no horizon is seen."""
    mesh = bpy.data.meshes.new("floor")
    # Its edge is far behind the place where it has become transparent.
    mesh.from_pydata([(x * 40 * reach, y * 40 * reach, 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [], [(0, 1, 2, 3)])
    look = {"metal": 0, "coat": 0, "clear": 0, "glow": [0, 0, 0], "grain": 0, "relief": 0}
    made = material("floor", {**look, "colour": ground[0], "rough": ground[1]})
    nodes, links = made.node_tree.nodes, made.node_tree.links
    spot, far, ramp, clear, mix = (nodes.new(f"ShaderNode{n}") for n in ("TexCoord", "VectorMath", "MapRange", "BsdfTransparent", "MixShader"))
    far.operation, ramp.interpolation_type = "LENGTH", "SMOOTHSTEP"
    links.new(spot.outputs["Object"], far.inputs[0])
    links.new(far.outputs["Value"], ramp.inputs["Value"])
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.45 * reach, reach
    links.new(ramp.outputs["Result"], mix.inputs[0])
    links.new(nodes["Principled BSDF"].outputs[0], mix.inputs[1])
    links.new(clear.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], nodes["Material Output"].inputs[0])
    mesh.materials.append(made)
    link("floor", mesh).location = middle


# --- Picture -------------------------------------------------------------------------------------------------------------------------
def settings(job):
    """Quality of the calculation. ``draft``: 40 % of each side and few rays, to place a camera. A graphics processor is used when there is one."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    # Few rays and a program that removes the noise: much faster than enough rays for a clean picture.
    scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.denoiser = (24 if job["draft"] else 160), True, "OPENIMAGEDENOISE"
    # Stops early where the picture is already clean, as in an empty background.
    scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = True, 0.02
    # Behind a window and a clear panel, a ray crosses up to ten faces before it meets something.
    scene.cycles.max_bounces, scene.cycles.transmission_bounces, scene.cycles.transparent_max_bounces = 14, 14, 16
    # Spots of light made by glass and polished metal: slow and full of noise.
    scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
    scene.render.resolution_x, scene.render.resolution_y = map(int, job["size"])
    scene.render.resolution_percentage = 40 if job["draft"] else 100
    # AgX renders strong lights as a film does: a hot wire stays orange.
    scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
    scene.view_settings.exposure = STUDIOS[job["studio"]["mood"]]["exposure"] + job["studio"]["exposure"]
    # Blender writes the name of the file, the date and the computer inside a picture. A public picture must not tell where it was made.
    for word in dir(scene.render):
        if word.startswith("use_stamp"):
            setattr(scene.render, word, False)
    preferences = bpy.context.preferences.addons["cycles"].preferences
    # Apple, then the two interfaces of NVIDIA. Without any of them, as on the machines of GitHub, the processor does the work.
    for kind in ("METAL", "OPTIX", "CUDA"):
        try:
            preferences.compute_device_type = kind
        except TypeError:                               # not on this kind of computer
            continue
        preferences.get_devices()
        for device in preferences.devices:
            device.use = device.type == kind
        if any(d.use for d in preferences.devices):
            scene.cycles.device = "GPU"
            return


def main(job):
    """Make the picture, in the two formats that ``page.py`` needs. Everything is calculated once and written twice."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    everything = build(job)
    subject = [points(piece) for names, piece in everything if matches(names, job["camera"]["subject"])]
    if not subject:
        raise RuntimeError(f"camera.subject: no part is named {', '.join(job['camera']['subject'])}")
    # The camera comes before the lamps, which are placed around it.
    view = camera(job["camera"], np.concatenate(subject), job["size"])
    studio(job["studio"], view, min(float(points(piece)[:, 2].min()) for _, piece in everything))
    settings(job)
    bpy.ops.render.render()
    result, form = bpy.data.images["Render Result"], bpy.context.scene.render.image_settings
    for kind, suffix in (("JPEG", ".jpg"), ("WEBP", ".webp")):
        form.file_format, form.color_mode, form.quality = kind, "RGB", int(job["quality"])
        result.save_render(job["target"] + suffix, scene=bpy.context.scene)


if __name__ == "__main__":
    # Blender keeps what is before "--" for itself and gives the complete line to the program.
    main(json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8")))
