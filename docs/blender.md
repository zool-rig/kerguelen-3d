# 9. Scène Blender

Toutes les commandes se lancent depuis la racine du dépôt.

```bash
blender -b --python scripts/build_scene.py                       # écrit scenes/kerguelen.blend (~4 s)
blender -b --python scripts/build_scene.py -- --lod 60           # maillage 60 m (défaut 120)
blender -b --python scripts/build_scene.py -- --lod 30_rtin20_c60  # RTIN (MNT 30 m, seuil 20 m, côte 60 m)
blender -b --python scripts/build_scene.py -- --textures tex10m  # albedo et eau en UDIM 10 m
blender -b --python scripts/build_scene.py -- --names Peaks,Lakes # noms visibles (défaut Peaks,Places ; all, none)
blender --python scripts/build_scene.py                          # ouvre la scène sans l'écrire
```

`--udim 3` / `--udim 4` sont des raccourcis pour `--textures tex10m` / `tex7m5`.

Part d'une scène vide et importe `kerguelen.usda` avec les variants demandés : maillage
(normales du fichier importées comme normales personnalisées) et matériau
UsdPreviewSurface. L'import de Blender 5.3 traduit tout le matériau : UDIM,
jeux d'UV `st_xF` → *UV Map*, scale / bias → *Multiply Add*, normal map → *Normal Map*
(sur `st`, l'UV active, qui sert aussi aux tangentes).
Le script n'ajoute que ce que l'USD ne décrit pas : filtrage bicubique des textures
(*Cubic*, moins de marches vues de près ; l'import les laisse en *Linear*), un soleil
rasant venant du nord-ouest, un World bleu-gris faible, un clipping de 1 m à 500 km et
une vue cadrée sur l'île (shading laissé en *Solid* : *Material Preview* charge toutes
les textures à l'ouverture). Réécrit `scenes/kerguelen.blend` : faire les réglages durables
dans le script plutôt que dans le `.blend`.

**Toponymes** : chaque lieu de `/Kerguelen/Names` devient un Empty qui porte son vrai nom
(`kerguelen:name`, accents compris ; doublon → `.001`), précédé d'une icône par famille
(⛰ sommets, ❄ glaciers, 🏞 relief, 🏝 îles, 🏖 côte, ⚓ mer, 💧 lacs, 〰 rivières, 🏠 lieux
habités, 🌿 milieux ; monochromes, Blender embarquant Noto Emoji), et l'affiche dans le viewport
(*Object › Viewport Display › Name*). Les Empties de famille de l'USD, tous à l'origine,
sont remplacés par des collections (`Names › Peaks`, `Lakes`…) : c'est le « contrôleur »
de visibilité. Dans l'Outliner, l'œil d'une collection montre ou cache une famille,
Ctrl + clic l'isole, l'œil de `Names` coupe toutes les étiquettes. Visibles à l'ouverture :
`--names` (défaut `Peaks,Places`). Les lignes de relation sont masquées (*Overlays*).

L'import USD de Blender ne permet pas de choisir un variant : le script importe un
calque temporaire qui sous-calque `kerguelen.usda` et ne change que la sélection
(`over "Kerguelen" (variants = {string lod = "lod60" …})`). Au LOD 30, l'import prend
~10 s et 3,7 Go de RAM, sans normal map.
