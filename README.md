# Défi 01 · Sketch2CNC

Hackathon Alvéoles × Epitech, mercredi 2 décembre, TechSud, Saint-Pierre.

Un atelier local pour importer un croquis de meuble, explorer des rendus, retenir une proposition puis préparer un gabarit CAO et ses contours de découpe.

## Lancer l’atelier

Prérequis Node.js 24, pnpm, uv et Python 3.11. Les services Ollama et ComfyUI doivent être installés sur la machine. Voir [IA_LOCALE.md](IA_LOCALE.md).

```bash
pnpm install --frozen-lockfile
uv sync --directory backend --frozen
pnpm setup:models
```

La dernière commande télécharge une seule fois le petit modèle de détourage U2NetP. Les projets et les images restent ensuite sur la machine.

Ouvrir Ollama et lancer ComfyUI sur `127.0.0.1:8188` avec ses options hors ligne.

```bash
# Depuis le dossier d’installation de ComfyUI
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python main.py \
  --listen 127.0.0.1 --port 8188 --offline --disable-auto-launch
```

Modèles attendus dans ComfyUI

- `checkpoints/DreamShaper_8_pruned.safetensors`
- `controlnet/control_v11p_sd15_lineart_fp16.safetensors`
- `loras/lcm-lora-sdv1-5.safetensors`

Le modèle Ollama attendu est `qwen2.5vl:7b`, sur `127.0.0.1:11434`.

Lancer ensuite ces deux commandes dans deux terminaux depuis ce dépôt.

```bash
pnpm api
pnpm dev
```

Ouvrir [l’atelier local](http://127.0.0.1:5173/). L’API écoute uniquement sur `127.0.0.1:8787`. Vite relaie les routes `/api` au serveur local.

## Parcours disponible

1. Créer ou choisir un projet. Importer une image JPG, PNG ou WebP, puis recadrer une seule vue. Redresser le plan photographié avec les quatre coins réglables. ComfyUI propose trois croquis au trait guidés par votre intention. Comparer les propositions au dessin de départ et valider explicitement le croquis propre avant les rendus. Le croquis original est conservé.
2. Choisir la finition et l’intention. Lancer le rendu avec DreamShaper 8, ControlNet Lineart et LCM. L’analyse facultative avec Qwen décrit les éléments visibles et n’invente pas de cotes.
3. Comparer les rendus conservés et valider une proposition. Modifier le croquis, la finition, l’intention ou l’angle demande une nouvelle validation.
4. Demander une vue studio ou une mise en situation. Le décor est généré séparément, puis la chaise détourée y est composée. Contrôler le détourage et la cohérence de la lumière. Une vue absente du croquis est une interprétation à valider. Pour conserver sa géométrie, recadrer le dessin correspondant.
5. Exporter le croquis, le cadrage, le vrai rendu validé, ses réglages et ses mises en situation dans une archive ZIP.
6. En fabrication, choisir explicitement le gabarit « Chaise en panneaux droits ». Saisir ses dimensions, la hauteur d’assise, les montants, le panneau disponible, le principe d’assemblage et l’outillage. Un exemple peut être chargé puis modifié.
7. Construire et examiner le modèle 3D, les pièces placées sur le panneau et le plan de contrôle. Après validation, télécharger STEP, GLB, SVG, DXF, paramètres JSON et plan SVG.

## Limites du gabarit de fabrication

La chaise en panneaux droits est un prototype paramétrique de cinq pièces, indépendant de la coque courbe Atto. Le croquis seul ne décrit pas suffisamment le cintrage et les assemblages de cette coque pour en déduire une construction exacte.

Les dimensions sont choisies par le designer. Les pièces ne se chevauchent pas dans le modèle. La disposition sur le panneau conserve leur orientation et signale un panneau trop petit. Elle ne constitue pas un optimiseur de placement.

Les exports 2D contiennent des contours nominaux en millimètres. Les calques `CUT`, `DRILL` et `STOCK` distinguent les contours de pièces, les perçages et le panneau. Le rayon des angles rentrants correspond au rayon de la fraise. Les perçages de vis demandent un outil dédié. Les avant-trous sur chants, la quincaillerie, le sens du fil, la résistance, la compensation outil et les parcours restent à contrôler et préparer avant usinage. Aucun G-code n’est généré.

## Données et vérification

SQLite, les croquis, les rendus et les fichiers CAO sont conservés dans `.local-data/`, exclu de Git. Sauvegarder ce dossier complet pour conserver les projets. `SKETCH2CNC_DATA` permet de choisir un autre emplacement. Les tâches IA sont sérialisées pour limiter la concurrence en mémoire. Une opération interrompue au redémarrage est signalée et peut être relancée.

```bash
pnpm test
pnpm build
```

Les tests vérifient la persistance, les écritures concurrentes, les imports et cadrages, les validations, les archives, les erreurs des services locaux et la réouverture des fichiers CAO avec leurs dimensions.

## Sources et crédits

- [Sujet du hackathon](sujet/SUJET.md) et [version PDF](sujet/SUJET.pdf)
- [Starter pack du designer](starter-pack/)
- [Documentation build123d](https://build123d.readthedocs.io/en/latest/)
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI), [Ollama](https://github.com/ollama/ollama) et [rembg](https://github.com/danielgatis/rembg)

Les références Atto sont fournies par Anthony, © Anthony, avec son accord pour le hackathon. Les rendus générés restent des propositions à contrôler avec le designer. Le développement se fait en branches et Pull Requests, sans écriture directe sur `main`.
