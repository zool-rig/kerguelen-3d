# Installation détaillée

En temps normal, `scripts/build_all.sh` suffit (voir le README) : il crée le venv,
vérifie l'environnement, télécharge les données et enchaîne toute la chaîne (voir
« Construction automatique » dans [l'index](README.md#construction-automatique)). Cette
page détaille ce qu'il fait, pour dépanner ou lancer les scripts un par un.

`scripts/check_env.sh` fait le diagnostic sans rien installer : version de GDAL,
programmes et scripts `gdal_*.py`, pilotes OSM et GPKG, modules Python du venv,
Blender, Godot, données téléchargées. Il dit, pour chaque manque, la commande qui le
corrige.

## 1. Outils GDAL (ligne de commande)

Les scripts shell appellent les outils GDAL ≥ 3.8 : `gdalbuildvrt`, `gdalwarp`,
`gdal_translate`, `gdaldem`, `gdal_rasterize`, `ogr2ogr` (programmes compilés) et
`gdal_calc.py`, `gdal_proximity.py`, `gdal_sieve.py` (scripts Python). Le `rasterio` du
venv embarque sa propre copie de GDAL, mais **sans ces outils** : il faut les installer
sur le système.

**Ubuntu / Debian** : les programmes sont dans `gdal-bin`, les scripts `.py` dans
`python3-gdal`. Il faut les deux paquets.

```bash
sudo apt update
sudo apt install gdal-bin python3-gdal
```

**Fedora**

```bash
sudo dnf install gdal python3-gdal
```

**macOS (Homebrew)** : un seul paquet fournit tout.

```bash
brew install gdal
```

Les scripts `gdal_*.py` s'exécutent avec le Python fourni par le paquet
(`/usr/bin/python3` sous Ubuntu), même quand le venv est activé. Il n'est donc pas
nécessaire d'installer le paquet Python `gdal` dans le venv.

**Vérification** : la version doit être ≥ 3.8, la boucle ne doit rien afficher et les
pilotes OSM et GPKG doivent apparaître.

```bash
gdalinfo --version
for t in gdalbuildvrt gdalwarp gdal_translate gdaldem gdal_rasterize ogr2ogr \
         gdal_calc.py gdal_proximity.py gdal_sieve.py; do
  command -v "$t" >/dev/null || echo "manquant : $t"
done
ogrinfo --formats | grep -E '^\s*(OSM|GPKG)'
```

Si seuls les `gdal_*.py` manquent sous Ubuntu, c'est que `python3-gdal` n'est pas installé.

## 2. Environnement Python

```bash
uv venv && uv pip install -r requirements.txt      # ou : python -m venv .venv && .venv/bin/pip install -r requirements.txt
source .venv/bin/activate
```

## 3. Données

```bash
scripts/download_data.sh                           # tuiles Copernicus (~42 Mo)
scripts/download_osm.sh                            # extrait OpenStreetMap (~50 Mo, ~40 s)
```

Si `download_osm.sh` échoue avec `error: 502` (ou 504, 429), c'est le serveur Overpass
public qui est saturé, pas la requête : réessayer quelques minutes plus tard (charge
visible sur https://overpass-api.de/api/status), ou remplacer l'URL dans le script par un
miroir (`https://overpass.kumi.systems/api/interpreter`,
`https://overpass.private.coffee/api/interpreter`).

Les deux jeux de Recherche Data Gouv bloquent les téléchargements automatiques : les
récupérer à la main dans un navigateur.

- `data/raw/modis_landscapes/` : tous les fichiers de https://doi.org/10.57745/2E1IKK
  (seulement pour recalibrer la végétation, voir [05-textures.md](05-textures.md) : les
  valeurs retenues sont déjà dans `splat.py`) ;
- `data/raw/inrae/` : le PDF de https://doi.org/10.57745/BIZOOT (documentation des
  classes de végétation, pas utilisé par les scripts).

## 4. Logiciels (facultatifs)

| Logiciel | Sert à | Pages |
|---|---|---|
| Blender ≥ 5.3 (`blender` dans le PATH) | scène Blender, export glTF pour Godot, rendus et captures de la doc | [08](08-blender.md), [09](09-godot.md) |
| Godot 4.7 (`godot` dans le PATH) | le projet `godot/` | [09](09-godot.md) |
| OpenUSD complet (usdview, `usdrecord`) | inspecter l'USD ; rendus Storm de la doc (`USD_ROOT`, défaut `~/usd_root`) | [07](07-usd.md) |

Le paquet Python `usd-core` du venv suffit à écrire et lire l'USD ; il ne contient ni
usdview ni `usdrecord`. Blender embarque son propre module `pxr`.
