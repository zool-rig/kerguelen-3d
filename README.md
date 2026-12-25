# Kerguelen 3D

Le relief réel de l'archipel des Kerguelen, en 3D : du modèle numérique de terrain
satellite à un fichier USD riche, une scène Blender et un jeu Godot où l'on survole l'île.

<div align="center">

<img src="docs/img/index/kerguelen_vol.webp" alt="Survol de l'archipel dans le projet Godot : le mont Ross, la mer et son écume près de l'île Longue, puis les îles du golfe du Morbihan avec leurs noms">

<em>Vol scripté dans le projet Godot (<code>scripts/doc_godot_video.gd</code>) : arrivée sur le mont Ross, la mer près de l'île Longue, puis les îles du golfe du Morbihan avec leurs noms.</em>

<table><tr><td align="center">
<br>
🎮 &nbsp;<b><a href="https://zool-rig.github.io/kerguelen-3d/">Survoler l'archipel dans le navigateur</a></b>&nbsp; 🏔️
<br><br>
<sub>Version allégée · ~45 Mo à télécharger · ordinateur avec clavier et souris</sub>
<br><br>
</td></tr></table>

</div>

À partir du modèle numérique de terrain **Copernicus GLO-30** (un pixel d'environ 30 m)
et d'**OpenStreetMap**, une chaîne de scripts produit :

- **un fichier USD** (`output/kerguelen.usda`) : maillages à plusieurs résolutions (30,
  60, 120, 600 m et un maillage adaptatif, au choix par variantSet), matériau avec
  normal map et texture procédurale (neige, roche, éboulis, végétation, lacs) calée sur
  des données réelles, et ~1 200 noms de lieux (sommets, lacs, îles, baies…) posés sur
  le relief ;
- **une scène Blender** reconstruite à partir de cet USD ;
- **un projet Godot** où l'on survole l'île : terrain qui s'affine quand on s'approche
  (jusqu'à 30 m), mer animée, noms des lieux, menu de recherche et vol automatique.

![L'archipel des Kerguelen vu du sud : la calotte Cook enneigée à gauche, les fjords et la péninsule Courbet à droite](docs/img/kerguelen.jpg)

*L'archipel vu du sud, rendu Cycles de la scène Blender (relief exagéré ×2).*

![Le Mont Ross enneigé au-dessus de versants herbeux, la mer au premier plan](docs/img/kerguelen_ross.jpg)

*Le mont Ross (1 850 m), point culminant de l'archipel : maillage à 30 m, relief réel (×1).*

## Du satellite au jeu, en neuf étapes

![Une vignette par étape : relief, maillage, maillage adaptatif, normal map, texture, noms, USD, Blender, Godot](docs/img/index/parcours.jpg)

Chaque étape a sa page dans [docs/](docs/README.md), à lire dans l'ordre :

1. [**Le relief**](docs/01-mnt.md) : le MNT Copernicus est reprojeté sur une grille en
   mètres centrée sur l'archipel.
2. [**Le maillage**](docs/02-maillage.md) : un sommet par pixel, la côte découpée
   proprement, plusieurs résolutions (LOD).
3. [**Le maillage adaptatif**](docs/03-rtin.md) : grands triangles sur les pentes
   régulières, petits sur les crêtes (RTIN) ; 25 fois moins de sommets que la grille 30 m.
4. [**La normal map**](docs/04-normal-map.md) : le détail du relief 30 m rendu à
   l'éclairage d'un maillage léger.
5. [**La texture**](docs/05-textures.md) : des règles déduisent du relief ce qui couvre
   le sol, calées sur des images satellite et sur MODIS.
6. [**Les noms**](docs/06-osm.md) : toponymes, glaciers et lacs d'OpenStreetMap.
7. [**L'USD**](docs/07-usd.md) : un fichier racine qui assemble tout, avec des variants
   pour choisir maillage et textures.
8. [**Blender**](docs/08-blender.md) : la scène reconstruite par script depuis l'USD.
9. [**Godot**](docs/09-godot.md) : le survol de l'île, terrain par tuiles, mer, noms.

Un [glossaire](docs/glossaire.md) explique les termes (MNT, LOD, UDIM, splat map,
payload…).

## Télécharger

Les résultats sont prêts à l'emploi dans la
[dernière release](https://github.com/zool-rig/kerguelen-3d/releases/latest), sans rien
installer d'autre :

| Archive | Contenu |
|---|---|
| `kerguelen-usd` (~640 Mo) | `kerguelen.usda` : maillages 30, 60, 120, 600 m et RTIN (variantSet `lod`), textures 30 m, 10 m et 7,5 m en UDIM (variantSet `textures`), normal maps, ~1 200 toponymes |
| `kerguelen-blender` (~80 Mo) | `kerguelen.blend` : maillage 120 m, textures 30 m empaquetées, toponymes |
| `kerguelen-godot-linux`, `-windows` (~190 Mo) | le jeu complet (terrain jusqu'à 30 m), voir ci-dessous |

### Lancer le jeu

1. Télécharger l'archive de son système dans la
   [release](https://github.com/zool-rig/kerguelen-3d/releases/latest) et la décompresser.
   `Kerguelen.pck` (les données, ~500 Mo) doit rester **à côté** de l'exécutable.
2. Lancer le jeu :
   - **Windows** : double-cliquer sur `Kerguelen.exe`. Le jeu n'est pas signé :
     si Windows affiche « Windows a protégé votre ordinateur », cliquer sur
     *Informations complémentaires* puis *Exécuter quand même*.
   - **Linux** : `./Kerguelen.x86_64` dans le dossier. Si le fichier n'est pas
     exécutable (certains outils de décompression perdent ce droit) :
     `chmod +x Kerguelen.x86_64`.
3. Cliquer dans la fenêtre pour prendre la souris ; **F1** affiche l'aide.

| Touches | Action |
|---|---|
| Z Q S D (W A S D en QWERTY) | avancer, se décaler, reculer |
| Espace / Maj | monter / descendre |
| souris, molette | regarder, vitesse |
| Échap | libérer la souris |
| Tab | chercher un lieu et y voler |
| F1 / F2 / F3 | aide / noms / interface |

Il faut une carte graphique compatible **Vulkan** (sinon le jeu bascule sur OpenGL).
Pas de version macOS : elle demanderait une signature Apple.
Sans rien installer, la [version web](https://zool-rig.github.io/kerguelen-3d/) est
plus légère (terrain jusqu'à 60 m).

## Installation

Pour tout régénérer à partir des données brutes, il faut **GDAL ≥ 3.8** (outils en ligne de commande) et **Python 3**, plus, selon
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
scripts/build_all.sh udim godot            # + textures 7,5 m et tout ce que lit le projet Godot (~15 min)
godot --path godot                         # survol de l'île
scripts/build_all.sh all                   # tout
```

En cas de problème : [docs/installation.md](docs/installation.md) (installation pas à pas,
dépannage).

## Données

Copernicus DEM GLO-30 (© DLR, © Airbus, programme Copernicus), OpenStreetMap
(© contributeurs OpenStreetMap, ODbL), paysages radiométriques MODIS (Lemettais et al.
2025). Détail et licences : [docs/sources.md](docs/sources.md).

Le dépôt ne contient que le code et la documentation : les données se téléchargent, tout
le reste se régénère avec les scripts.

## Licence

Code et documentation : [MIT](LICENSE). Les données dérivées (maillages, textures,
toponymes) restent soumises aux licences de leurs sources : en particulier, les toponymes,
glaciers et lacs tirés d'OpenStreetMap sont sous ODbL. Voir [docs/sources.md](docs/sources.md).
