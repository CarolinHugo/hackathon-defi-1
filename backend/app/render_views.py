import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

VIEWS = {
    "front": "Face",
    "side": "Profil",
    "top": "Dessus",
    "perspective": "Perspective",
}


def blender_binary():
    candidates = [
        os.environ.get("BLENDER_PATH"),
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
    ]
    return next((p for p in candidates if p and Path(p).is_file()), None)


def render_views(mesh_path, settings, progress, stop):
    executable = blender_binary()
    if not executable:
        raise RuntimeError(
            "Blender est introuvable. Installez Blender ou renseignez BLENDER_PATH."
        )
    with tempfile.TemporaryDirectory(prefix="sketch2cnc-views-") as tmp:
        directory = Path(tmp)
        from .materials import Material, shader_values

        (directory / "settings.json").write_text(
            json.dumps(
                {
                    **settings,
                    "shader": shader_values(
                        Material.model_validate(settings["material"])
                    ),
                }
            )
        )
        command = [
            executable,
            "--background",
            "--python",
            str(Path(__file__).with_name("blender_render.py")),
            "--",
            str(mesh_path.resolve()),
            str(directory / "settings.json"),
            str(directory / "renders"),
        ]
        with (directory / "render.log").open("w+") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            try:
                import time

                deadline = time.monotonic() + 600
                while process.poll() is None:
                    if stop.wait(0.5) or time.monotonic() > deadline:
                        raise RuntimeError(
                            "Lot interrompu ou délai de rendu dépassé. Relancez les quatre vues."
                        )
                    count = len(list((directory / "renders").glob("*.png")))
                    progress(
                        phase=f"Rendu du même modèle avec Blender · {count}/4 vues"
                    )
                if process.returncode:
                    log.seek(0)
                    import logging

                    logging.getLogger(__name__).error("Blender: %s", log.read()[-6000:])
                    raise RuntimeError(
                        "Le rendu Blender a échoué. Consultez le journal local."
                    )
                results = []
                for key, name in VIEWS.items():
                    with Image.open(directory / "renders" / (key + ".png")) as image:
                        rgba = image.convert("RGBA")
                        white = Image.new("RGBA", rgba.size, "white")
                        white.alpha_composite(rgba)
                        results.append((key, name, white.convert("RGB")))
                return results
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


def write_material_model(mesh_path, material, destination):
    import numpy as np
    import trimesh
    from .materials import Material, shader_values

    data = json.loads(Path(mesh_path).read_text())
    values = shader_values(Material.model_validate(material))
    color = values["color"].lstrip("#")
    rgba = [int(color[i : i + 2], 16) for i in (0, 2, 4)] + [255]
    scene = trimesh.Scene()
    rotation = trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])
    for part in data["parts"]:
        mesh = trimesh.Trimesh(
            vertices=part["vertices"], faces=part["faces"], process=False
        )
        mesh.apply_scale(0.001)
        mesh.apply_transform(rotation)
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                baseColorFactor=rgba,
                roughnessFactor=values["roughness"],
                metallicFactor=0,
            )
        )
        scene.add_geometry(mesh, node_name=part["name"], geom_name=part["name"])
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    Path(destination).write_bytes(scene.export(file_type="glb"))
