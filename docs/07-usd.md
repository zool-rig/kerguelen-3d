# 7. L'USD : racine, variants, matériau

*Page en cours de réécriture : contenu repris de l'ancienne page terrain.*

`assemble_usd.py` écrit la racine `output/kerguelen.usda` (lancé par `build_lods.sh`, à relancer après les textures) :

```
/Kerguelen                 defaultPrim
  variantSet lod      = lod30 | lod60 | lod120 (défaut) | lod600 | lod30_rtin20_c60
  variantSet textures = tex30m (défaut) | tex10m | tex7m5    (selon les fichiers présents)
  Terrain                  payload @./terrain_<variant>.usdc@</Kerguelen/terrain> (variant lod)
    kerguelen:resolution   N
    kerguelen:rtinMaxError S (variants RTIN)
    kerguelen:rtinCoast    C (variants RTIN _cC)
    material:binding       → Looks/Terrain
  Looks/Terrain            Material UsdPreviewSurface (voir ci-dessous)
  Names                    référence @./kerguelen_names.usda@ (étape 8), si le fichier existe
```

- **variantSet** pour choisir une version (les sublayers, eux, s'empilent) ;
  **payload** pour ne lire un maillage que s'il est sélectionné et chargé
  (`Usd.Stage.Open(…, Usd.Stage.LoadNone)` n'en lit aucun).

**Matériau** (`/Kerguelen/Looks/Terrain`, commun à tous les variants) :

| Nœud | Type | Rôle |
|---|---|---|
| `Surface` | `UsdPreviewSurface` | metallic 0 |
| `StReader` | `UsdPrimvarReader_float2` | primvar `st` |
| `Albedo` | `UsdUVTexture`, sRGB | → `diffuseColor` |
| `Water` | `UsdUVTexture`, raw | `r` → `roughness`, scale −0,85 / bias 0,9 : 0,9 (terre) → 0,05 (lac) |
| `Normal` | `UsdUVTexture`, raw | → `normal`, scale 2 / bias −1 ; défini dans le variant `lod` (pas au LOD 30) |
| `UdimSt` | `UsdPrimvarReader_float2` | primvar `st_x3` / `st_x4`, variants `tex10m` et `tex7m5` seulement |

UsdPreviewSurface n'a pas de *Map Range* : les remappages passent par les entrées
`scale` / `bias` de `UsdUVTexture` (sortie = texture × scale + bias). Chaque variant
n'ajoute que ce qui dépend de lui : la normal map pour `lod`, les fichiers albedo / eau
et le facteur UDIM pour `textures`. Les textures étant produites aux étapes 6 et
suivantes, relancer `python scripts/assemble_usd.py` après elles (et après
`hires_textures.py` pour les variants UDIM). Vérifié avec `usdchecker` et sur les
12 combinaisons de variants.
