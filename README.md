# Défi 01 · Sketch2CNC

Hackathon Alvéoles × Epitech, mercredi 2 décembre, TechSud, Saint-Pierre.

Un atelier local pour passer du croquis d’une assise en bois aux propositions propres, aux quatre vues du même meuble et à son dossier de production. Les décisions restent au designer.

## Lancer l’atelier

Prérequis : Node.js 24, pnpm, uv, Python 3.11, [Blender](https://www.blender.org/download/), Ollama et ComfyUI. Voir aussi [IA_LOCALE.md](IA_LOCALE.md).

```bash
pnpm install --frozen-lockfile
uv sync --directory backend --frozen
pnpm setup:models
```

La dernière commande télécharge une seule fois U2NetP pour le détourage. Après installation des dépendances et modèles, le fonctionnement ne demande aucun service en ligne.

Ouvrir Ollama avec le modèle `qwen2.5vl:7b` sur `127.0.0.1:11434`, puis lancer ComfyUI depuis son dossier d’installation :

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python main.py \
  --listen 127.0.0.1 --port 8188 --offline --disable-auto-launch
```

Modèles attendus dans ComfyUI :

- `checkpoints/DreamShaper_8_pruned.safetensors`
- `controlnet/control_v11p_sd15_lineart_fp16.safetensors`
- `loras/lcm-lora-sdv1-5.safetensors`

Blender est détecté dans le `PATH` ou dans `/Applications/Blender.app`. Ailleurs, définir `BLENDER_PATH` vers son exécutable. Les rendus Cycles utilisent le processeur par défaut ; `SKETCH2CNC_METAL=1` active Metal sur Mac compatible, avec une compilation initiale potentiellement longue.

Dans deux terminaux depuis le dépôt :

```bash
pnpm api
pnpm dev
```

Ouvrir [l’atelier local](http://127.0.0.1:5173/). L’API écoute uniquement sur `127.0.0.1:8787`. Vite relaie `/api` au serveur local.

## Parcours du designer

1. Créer ou choisir un projet. Importer une image JPG, PNG ou WebP, isoler une vue parmi celles de la feuille, puis régler les quatre coins de correction de perspective. L’original est conservé.
2. Décrire l’intention du dessin propre. ComfyUI produit trois propositions avec DreamShaper 8, ControlNet Lineart et LCM. Comparer les contours et sélectionner explicitement le croquis retenu.
3. Demander les tracés : les contours sont repérés dans les pixels du dessin. Qwen lit uniquement les cotes écrites, avec texte source et confiance ; aucune cote lisible signifie une liste JSON vide. Les mesures sont saisies par le designer ou reprises explicitement depuis une cote détectée. Les valeurs d’exemple ne sont pas présentées comme des mesures du croquis.
4. Choisir les dimensions et comparer les contours au croquis. Demander un **ajustement des appuis** : la proposition conserve les dimensions, la coque, l’ouverture et les pieds, puis ajuste uniquement le chemin des flancs dans une marge limitée autour du dessin. Comparer les traits actuels et proposés avant de cliquer « Utiliser ces appuis et voir le modèle ». Le modèle reste non validé. Les huit groupes de points restent accessibles dans « Ajuster manuellement les tracés ». Le bilan compare largeur, profondeur, hauteur et hauteur d’assise choisies/calculées, puis signale les collisions et les écarts d’appui. Comparer enfin la 3D au croquis et valider sa forme.
5. Choisir parmi cinq bois, une finition brute, huilée ou peinte, une couleur personnalisée, la rugosité et le veinage. Générer en une fois **face, profil, dessus et perspective**, sur fond blanc. Blender utilise exactement les mêmes maillages et la même matière pour les quatre caméras ; aucune diffusion ne modifie ensuite leur forme. Valider le lot complet.
6. Décrire le décor et créer la mise en situation. Le décor est généré séparément en local, puis le meuble de la perspective validée est détouré et composé. Contrôler le détourage, la lumière et le contact au sol, puis retenir explicitement la mise en situation. Seule la situation choisie entre dans le package.
7. En fabrication, conserver ce même meuble. Choisir le panneau disponible, la fraise, l’espace entre pièces, le nombre de plis de la coque et le principe de fixation. Le bilan vérifie le passage de la fraise dans les ouvertures, les limites du panneau et les espacements. Les points bloquants empêchent la validation ; les écarts estimés aux rayons intérieurs sont signalés pour contrôle en FAO. Examiner le GLB, le STEP facetté, les contours repérés par épaisseur, la nomenclature et le guide d’assemblage. Télécharger le **plan PDF coté** : trois projections du modèle et détails de chaque pièce à plat, avec épaisseurs, ouvertures et longueurs propres à chaque pli. Valider le dossier après contrôle.
8. Ouvrir la **Synthèse** : avant/après, croquis retenu, quatre vues finales, situations et modèle 3D interactif. Télécharger un **package unique** contenant images, GLB, STEP, STL par pièce, SVG/DXF, plan, profil de cintrage, paramètres JSON, tracés source et guide. Une synthèse HTML consultable hors ligne accompagne l’archive.

Les tâches sont conservées et les validations explicites. Une modification du croquis, des tracés ou de la matière invalide les étapes dépendantes. Une tâche interrompue au redémarrage peut être relancée. Un lot partiel, une ancienne forme ou un dossier non validé ne peut pas devenir le package final.

## Construction prise en charge et limites

Le prototype reconstruit une **coque assise–dossier à simple courbure et deux flancs plans**, à partir de tracés éditables sur le croquis. La détection des contours tient compte de la taille, des marges et de l’orientation du dessin. Les plans d’assise et de dossier s’appuient sur les contours et leur jonction commune. Les petits doubles traits sont régularisés dans une marge bornée. Plusieurs meubles ou plusieurs ouvertures demandent de revoir le cadrage ou le périmètre : aucun élément supplémentaire n’est supprimé silencieusement. La détection et les appuis proposés restent des aides : un dessin peu lisible demande une correction humaine. Ce n’est pas une reconstruction automatique universelle de n’importe quel meuble. Le précédent gabarit indépendant en panneaux droits est retiré de la génération.

**Choix 3D : maillage régénérable depuis les tracés et les dimensions.** Ce choix conserve une seule géométrie entre les vues, le visualiseur et les fichiers. Le STEP est un solide facetté de ce même maillage, pas un modèle NURBS lisse. Les modèles et dimensions restent modifiables depuis les tracés ; aucun modèle Rhino exact n’est déduit d’une seule perspective.

La coque est développée suivant sa fibre neutre puis répétée selon le nombre de plis choisis pour le lamellé-collé. Chaque pli possède son propre développé, calculé sur son rayon, et conserve l’ouverture. Les intersections, les appuis absents, les raccords effondrés et les profils dont l’épaisseur se croise sont refusés à la validation. Le fichier `quality.json` conserve les dimensions calculées et les contrôles d’appui avec le modèle. Une proposition d’ajustement ne modifie pas le projet avant adoption et devient caduque si les dimensions ou les tracés changent. Le contact géométrique ne constitue pas une vérification de résistance. Les flancs sont placés sur un panneau de leur propre épaisseur. Le placement conserve l’orientation et refuse un panneau trop petit ; ce n’est pas un optimiseur de nesting.

Les SVG/DXF utilisent des contours fermés nominaux en millimètres, avec calques `CUT` et `STOCK`. Les repères `P01…` figurent sur les aperçus et dans le calque DXF `LABELS`, séparé de la découpe. L’orientation cartésienne du DXF est conservée à l’affichage SVG. L’espace choisi est conservé exactement et doit être au moins égal au diamètre de fraise. Le placement réserve une marge de panneau de `max(10 mm, diamètre de fraise)` ; il conserve l’orientation des pièces et utilise un panneau par épaisseur. `cut-list.csv` fournit la nomenclature et `manufacturing-report.json` conserve les contrôles avec l’empreinte de la géométrie. Le PDF utilise des vues réduites cotées ; les vecteurs de découpe s’importent à 1:1.

Les perçages dont la position n’est pas définie ne sont pas inventés. Le profil de cintrage est fourni en JSON. Le bilan d’accessibilité vérifie la place réellement disponible pour une fraise circulaire en 2D et les passages durablement trop étroits ; il ne constitue pas une simulation complète d’usinage. Les résidus locaux aux angles restent signalés pour contrôle en FAO. Le moule, le retour élastique, la colle, le sens du fil, les contacts entre pièces, les fixations, la résistance, les attaches et la compensation restent à vérifier avec l’atelier. Aucun G-code n’est généré. Les anciens dossiers validés restent consultables ; un bilan de découpe périmé doit être régénéré avant validation ou export du package.

## Données et vérification

SQLite, croquis, rendus et dossiers sont conservés dans `.local-data/`, exclu de Git. Sauvegarder ce dossier complet. `SKETCH2CNC_DATA` permet de choisir son emplacement. Les opérations IA et les lots de rendu sont sérialisés pour limiter la concurrence en mémoire.

```bash
pnpm test
pnpm build
```

Les tests couvrent les conflits de sauvegarde, la correction de perspective, la sélection humaine, les invalidations, les contours issus d’un vrai dessin propre, l’ouverture du dossier, les volumes fermés, le GLB en mètres, la réouverture du STEP, les DXF en millimètres, les plis, la taille du panneau et les packages incomplets ou périmés.

## Sources et crédits

- [Sujet](sujet/SUJET.md), [PDF](sujet/SUJET.pdf) et [starter pack](starter-pack/)
- [Blender](https://www.blender.org/), [build123d](https://build123d.readthedocs.io/en/latest/), [OpenCV](https://opencv.org/) et [trimesh](https://trimesh.org/)
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI), [Ollama](https://github.com/ollama/ollama) et [rembg](https://github.com/danielgatis/rembg)

Les références Atto sont fournies par Anthony, © Anthony, avec son accord pour le hackathon. Les propositions restent à contrôler avec le designer. Développement en branches et Pull Requests, commits conventionnels en anglais.
