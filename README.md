# Défi 01 : SKETCH2CNC

> Hackathon Alvéoles × Epitech, mercredi 2 décembre, TechSud (Saint-Pierre)

Construire un assistant de design qui transforme le croquis d'une assise en bois en rendus photoréalistes,
puis en modèle 3D et en vecteurs de découpe CNC. Tout tourne en local, avec des outils gratuits et open source.

## Contenu

- [`sujet/SUJET.pdf`](sujet/SUJET.pdf) : le sujet complet (source : `sujet/SUJET.md`)
- [`starter-pack/`](starter-pack/) : le croquis de départ, les références et les sorties cibles du designer

## Démarrer

1. Cliquer sur **Use this template** pour créer le repo de votre équipe
2. Travailler en branches + Pull Requests, rien en direct sur `main`

## Maquette du dashboard

Prérequis de la maquette web, Node.js 24 et pnpm.

```bash
pnpm install
pnpm dev
```

Ouvrir <http://127.0.0.1:5173>. `pnpm build` vérifie les types TypeScript et construit la version de production.

Cette première maquette React permet d’importer un croquis, de comparer les références Atto, de choisir et valider une finition, puis d’exporter la sélection en ZIP. L’écran de fabrication permet de renseigner et télécharger des paramètres en JSON.

Les visuels de référence sont fournis par Anthony, © Anthony, avec son accord pour le hackathon. La génération locale est raccordée à ComfyUI (DreamShaper 8 + ControlNet Lineart + LCM). L’analyse du croquis utilise Ollama avec `qwen2.5vl:7b`. Les rendus et leur validation sont persistants. L’export ZIP contient les vrais croquis, le rendu validé et les réglages de génération. La CAO et les exports CNC restent à raccorder. Les projets, croquis et cadrages sont enregistrés dans SQLite et dans le dossier local `.local-data/`, exclu de Git. Ils sont conservés après rechargement du navigateur.

### Serveur local

Installer les dépendances avec `uv sync --directory backend`, puis lancer `pnpm api` dans un terminal et `pnpm dev` dans un autre. Ouvrir http://127.0.0.1:5173/. Le serveur API écoute uniquement sur 127.0.0.1:8787. `pnpm test` vérifie la persistance, les écritures concurrentes et les imports/recadrages.

Les angles studio Face, Profil, Dessus et Perspective sont disponibles. Une vue absente du croquis reste une interprétation à contrôler. Pour une vue fidèle, recadrer le dessin correspondant. La mise en situation conserve les pixels de la chaise détourée au-dessus d’un décor ComfyUI. Installer une fois le petit modèle de détourage U2NetP avec `pnpm setup:models`, puis les générations s’exécutent en local.
