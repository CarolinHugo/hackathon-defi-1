"""Run inside Blender: render the exact canonical meshes with a shared wood shader."""

import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1 :]
mesh_path, settings_path, output_path = map(Path, args)
data = json.loads(mesh_path.read_text())
settings = json.loads(settings_path.read_text())
material_settings = settings["material"]
shader = settings["shader"]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 32
scene.cycles.use_denoising = True
try:
    if os.environ.get("SKETCH2CNC_METAL") != "1":
        raise RuntimeError("CPU rendering selected")
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for device in prefs.devices:
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
except Exception:
    scene.cycles.device = "CPU"
scene.render.resolution_x = 768
scene.render.resolution_y = 768
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = True
scene.world = bpy.data.worlds.new("Studio blanc")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
scene.view_settings.view_transform = "AgX"

mat = bpy.data.materials.new("Bois choisi")
mat.use_nodes = True
nodes, links = mat.node_tree.nodes, mat.node_tree.links
bsdf = nodes.get("Principled BSDF")
color = shader["color"].lstrip("#")
rgb = [int(color[i : i + 2], 16) / 255 for i in (0, 2, 4)]
# Convert sRGB UI values to linear shader color.
rgb = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
bsdf.inputs["Roughness"].default_value = shader["roughness"]
bsdf.inputs["Coat Weight"].default_value = shader["coat"]
tex = nodes.new("ShaderNodeTexNoise")
tex.inputs["Scale"].default_value = 4
tex.inputs["Detail"].default_value = 3
coords = nodes.new("ShaderNodeTexCoord")
scale = nodes.new("ShaderNodeVectorMath")
scale.operation = "MULTIPLY"
scale.inputs[1].default_value = (75 * shader["grain"], 75 * shader["grain"], 2)
links.new(coords.outputs["Generated"], scale.inputs[0])
links.new(scale.outputs[0], tex.inputs["Vector"])
ramp = nodes.new("ShaderNodeValToRGB")
contrast = 0.045 if material_settings["finish"] == "painted" else 0.22
ramp.color_ramp.elements[0].color = tuple(v * (1 - contrast) for v in rgb) + (1,)
ramp.color_ramp.elements[1].color = tuple(min(1, v * (1 + contrast)) for v in rgb) + (
    1,
)
links.new(tex.outputs["Fac"], ramp.inputs[0])
links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
for part in data["parts"]:
    mesh = bpy.data.meshes.new(part["name"])
    mesh.from_pydata(
        [[v / 1000 for v in p] for p in part["vertices"]], [], part["faces"]
    )
    mesh.update()
    obj = bpy.data.objects.new(part["name"], mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    for poly in mesh.polygons:
        poly.use_smooth = False
all_vertices = [
    Vector([v / 1000 for v in p]) for part in data["parts"] for p in part["vertices"]
]
low = Vector([min(p[i] for p in all_vertices) for i in range(3)])
high = Vector([max(p[i] for p in all_vertices) for i in range(3)])
center = (low + high) / 2
span = max(high - low)
for name, location, energy, size in [
    ("Key", (-1.5, -2, 2.4), 220, 2),
    ("Fill", (2, -0.5, 1.8), 150, 2),
    ("Rim", (0, 2, 2.1), 180, 1.5),
]:
    light = bpy.data.lights.new(name, "AREA")
    light.energy = energy
    light.shape = "DISK"
    light.size = size
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
cam_data = bpy.data.cameras.new("Caméra")
cam = bpy.data.objects.new("Caméra", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
output_path.mkdir(parents=True, exist_ok=True)
for name, direction in [
    ("front", (0, -3, 0.03)),
    ("side", (3, 0, 0.03)),
    ("top", (0, 0, 3)),
    ("perspective", (1.7, -2.2, 1.2)),
]:
    cam.location = center + Vector(direction) * span
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.type = "PERSP" if name == "perspective" else "ORTHO"
    cam_data.lens = 60
    cam_data.ortho_scale = span * 1.35
    scene.render.filepath = str(output_path / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    print("VIEW_COMPLETE:" + name, flush=True)
