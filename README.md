# Kerguelen 3D

Le relief réel de l'archipel des Kerguelen, en 3D.

À partir du modèle numérique de terrain Copernicus GLO-30 (pixel d'environ 30 m) et
d'OpenStreetMap, une chaîne de scripts produit :

- **un fichier USD** (`output/kerguelen.usda`) : maillages à plusieurs résolutions
  (30, 60, 120, 600 m, au choix par variantSet), matériau avec normal map et texture
  procédurale (neige, roche, éboulis, végétation, lacs) calée sur des données réelles,
  et ~1 200 noms de lieux (sommets, lacs, îles, baies…) posés sur le relief ;
- **une scène Blender** reconstruite à partir de cet USD ;
- **un projet Godot** où l'on survole l'île, avec les noms des lieux.

![L'archipel des Kerguelen vu du sud : la calotte Cook enneigée à gauche, les fjords et la péninsule Courbet à droite](docs/img/kerguelen.jpg)

*L'archipel vu du sud, rendu Cycles de la scène Blender (relief exagéré ×2).*

![Le Mont Ross enneigé au-dessus de versants herbeux, la mer au premier plan](docs/img/kerguelen_ross.jpg)

*Le Mont Ross (1 850 m), point culminant de l'archipel : maillage à 30 m, relief réel (×1).*

Le dépôt ne contient que le code et la documentation : les données se téléchargent, tout
le reste se régénère avec les scripts.

## Installation

Il faut **GDAL ≥ 3.8** (outils en ligne de commande) et **Python 3**, plus, selon
l'usage, **Blender 5.3** et **Godot 4.7**.

```bash
sudo apt install gdal-bin python3-gdal     # Fedora : dnf install gdal python3-gdal ; macOS : brew install gdal
scripts/build_all.sh                       # → output/kerguelen.usda
```

`build_all.sh` crée l'environnement Python (`.venv`, avec [uv](https://docs.astral.sh/uv/)
s'il est là), vérifie les outils (`scripts/check_env.sh`), télécharge les données
(~90 Mo) et lance toute la chaîne. Il ne refait que ce qui manque ou dont une entrée a
changé ; `-f` recalcule tout.

```bash
scripts/build_all.sh blender               # + scenes/kerguelen.blend
scripts/build_all.sh godot                 # + terrain et icônes du projet Godot
godot --path godot                         # survol de l'île
scripts/build_all.sh all                   # tout, textures UDIM 10 m et 7,5 m comprises (~10 min de plus)
```

En cas de problème : [docs/installation.md](docs/installation.md) (installation pas à pas,
dépannage).

## Documentation

Le détail de chaque étape (options, conventions, choix et mesures) est dans
[docs/](docs/README.md).

## Données

Copernicus DEM GLO-30 (© DLR, © Airbus, programme Copernicus), OpenStreetMap
(© contributeurs OpenStreetMap, ODbL), paysages radiométriques MODIS (Lemettais et al.
2025). Détail et licences : [docs/sources.md](docs/sources.md).
