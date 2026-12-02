import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

VIEWS = {'front': 'Face', 'side': 'Profil', 'top': 'Dessus', 'perspective': 'Perspective'}


def blender_binary():
    candidates = [os.environ.get('BLENDER_PATH'), shutil.which('blender'), '/Applications/Blender.app/Contents/MacOS/Blender']
    return next((p for p in candidates if p and Path(p).is_file()), None)


def render_views(mesh_path, settings, progress, stop):
    executable = blender_binary()
    if not executable:
        raise RuntimeError('Blender est introuvable. Installez Blender ou renseignez BLENDER_PATH.')
    with tempfile.TemporaryDirectory(prefix='sketch2cnc-views-') as tmp:
        directory = Path(tmp)
        (directory/'settings.json').write_text(json.dumps(settings))
        command = [executable, '--background', '--python', str(Path(__file__).with_name('blender_render.py')), '--',
                   str(mesh_path.resolve()), str(directory/'settings.json'), str(directory/'renders')]
        with (directory/'render.log').open('w+') as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            try:
                import time
                deadline = time.monotonic()+600
                while process.poll() is None:
                    if stop.wait(.5) or time.monotonic()>deadline:
                        raise RuntimeError('Lot interrompu ou délai de rendu dépassé. Relancez les quatre vues.')
                    count = len(list((directory/'renders').glob('*.png')))
                    progress(phase=f'Rendu du même modèle avec Blender · {count}/4 vues')
                if process.returncode:
                    log.seek(0)
                    import logging
                    logging.getLogger(__name__).error('Blender: %s',log.read()[-6000:])
                    raise RuntimeError('Le rendu Blender a échoué. Consultez le journal local.')
                results=[]
                for key,name in VIEWS.items():
                    with Image.open(directory/'renders'/(key+'.png')) as image:
                        rgba=image.convert('RGBA');white=Image.new('RGBA',rgba.size,'white');white.alpha_composite(rgba)
                        results.append((key,name,white.convert('RGB')))
                return results
            finally:
                if process.poll() is None:
                    process.terminate()
                    try: process.wait(5)
                    except subprocess.TimeoutExpired: process.kill();process.wait()
