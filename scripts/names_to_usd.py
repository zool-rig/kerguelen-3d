#!/usr/bin/env python3
"""Toponymes OSM → output/kerguelen_names.usda, référencé en /Kerguelen/Names par la racine.

    /Names                         Scope, defaultPrim (→ /Kerguelen/Names dans kerguelen.usda)
      Peaks, Relief, Glaciers,     Scope par famille (voir FAMILIES)
      Islands, Coast, Sea, Lakes,
      Rivers, Places, Land
        Mont_Ross                  Xform, un par lieu, posé sur le relief
          xformOp:translate        (x, altitude, -y) : mêmes axes que le terrain (X est, -Z nord)
          displayName              le nom complet (accents, espaces), pour usdview / Maya
          kerguelen:name           idem, en attribut (lisible partout, export glTF compris)
          kerguelen:kind           type OSM d'origine (peak, bay, locality…)
          kerguelen:elevation      altitude du MNT 30 m sous le point, en m (×1)
          kerguelen:areaKm2        surface du polygone OSM (0 pour un point ou une rivière)
          kerguelen:osm            identifiant OSM (node/…, way/…, relation/…)

Source : data/processed/osm/names.csv (import_osm.sh), en coordonnées tmerc locales.
Altitude : aucun sommet OSM n'a de tag ele aux Kerguelen, on lit donc le MNT 30 m
(interpolation bilinéaire). Pour un sommet, le point OSM tombe rarement pile sur le
point haut : on prend le maximum dans un rayon de PEAK_RADIUS, limité aux pixels plus
proches de ce sommet que de tout autre sommet OSM (sa cellule de Voronoï), pour qu'une
butte ne prenne pas le point haut d'un voisin. Le point reste où OSM le met.
Les noms sur la mer (baies, fjords) valent 0. Pas d'exagération verticale : si le terrain
est exagéré, il faudra multiplier Y de la même façon.

Noms de prims : ASCII (accents retirés, le reste en _) pour rester lisibles par tous les
DCC et par glTF ; le vrai nom est dans displayName et kerguelen:name. Un même nom peut
exister deux fois dans une famille (Baie X en bay et en anse) : suffixe _2, _3…

Usage : python scripts/names_to_usd.py   (puis assemble_usd.py pour l'ajouter à la racine)
"""

import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
from pxr import Gf, Sdf, Usd, UsdGeom

ROOT = Path(__file__).resolve().parent.parent
NAMES = ROOT / "data/processed/osm/names.csv"
DEM = ROOT / "data/processed/kerguelen_local_30.tif"
OUT = ROOT / "output/kerguelen_names.usda"

PEAK_RADIUS = 300.0  # m : recherche du point haut (le nœud OSM du Mont Ross est à ~280 m du sien)

# Famille (Scope) → types OSM. Tout type absent tombe dans "Other".
FAMILIES = {
    "Peaks": ("peak", "volcano"),
    "Relief": ("saddle", "ridge", "valley", "cliff", "bare_rock", "cave_entrance"),
    "Glaciers": ("glacier",),
    "Islands": ("island", "islet", "archipelago"),
    "Coast": ("cape", "peninsula", "isthmus", "beach", "shingle", "arch", "stack"),
    "Sea": ("bay", "fjord", "channel", "strait", "detroit", "anse"),
    "Lakes": ("lake", "pond", "lagoon", "reservoir", "water"),
    "Rivers": ("river", "stream", "spring"),
    "Places": ("locality", "hamlet", "village", "town", "isolated_dwelling"),
    "Land": ("grassland", "wetland"),
}
FAMILY_OF = {kind: fam for fam, kinds in FAMILIES.items() for kind in kinds}

# Corrections du type OSM, par identifiant. Deux rochers côtiers célèbres sont tagués
# natural=peak : le MNT 30 m ne les voit pas, et la recherche du point haut prenait la
# falaise voisine (Arche +97 m, Doigt +61 m). Ils passent en Coast, altitude au nœud.
KIND_FIX = {
    "node/6096838965": "arch",    # Arche des Kerguelen
    "node/6069302688": "stack",   # Doigt de Saint Anne (aiguille)
}


def prim_name(name):
    """« Mont Ross » → Mont_Ross, « Anse de l’Antarctique » → Anse_de_l_Antarctique."""
    ascii_ = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    ident = re.sub(r"[^A-Za-z0-9]+", "_", ascii_).strip("_") or "Name"
    return f"_{ident}" if ident[0].isdigit() else ident


class Dem:
    """MNT 30 m : altitude bilinéaire et maximum local, en coordonnées tmerc."""

    def __init__(self, path):
        with rasterio.open(path) as src:
            self.z = src.read(1).astype(np.float64)
            nodata = src.nodata
            t = src.transform
        if nodata is not None:
            self.z[self.z == nodata] = 0.0
        self.z = np.maximum(self.z, 0.0)       # la mer vaut 0
        self.x0, self.y0, self.res = t.c, t.f, t.a

    def _ij(self, x, y):
        """Position continue en pixels, origine au centre du pixel (0, 0)."""
        return (x - self.x0) / self.res - 0.5, (self.y0 - y) / self.res - 0.5

    def height(self, x, y):
        fi, fj = self._ij(x, y)
        rows, cols = self.z.shape
        i0 = int(np.clip(np.floor(fi), 0, cols - 2))
        j0 = int(np.clip(np.floor(fj), 0, rows - 2))
        u, v = np.clip(fi - i0, 0, 1), np.clip(fj - j0, 0, 1)
        z = self.z[j0:j0 + 2, i0:i0 + 2]
        return float((z[0, 0] * (1 - u) + z[0, 1] * u) * (1 - v)
                     + (z[1, 0] * (1 - u) + z[1, 1] * u) * v)

    def local_max(self, x, y, radius, others=()):
        """Maximum du MNT dans le disque de rayon radius autour de (x, y), limité aux
        pixels plus proches de (x, y) que de chacun des points others (x, y)."""
        fi, fj = self._ij(x, y)
        r = int(np.ceil(radius / self.res))
        i, j = int(round(fi)), int(round(fj))
        jj, ii = np.mgrid[-r:r + 1, -r:r + 1]
        jj = np.clip(jj + j, 0, self.z.shape[0] - 1)
        ii = np.clip(ii + i, 0, self.z.shape[1] - 1)
        px = self.x0 + (ii + 0.5) * self.res     # centres des pixels, en m
        py = self.y0 - (jj + 0.5) * self.res
        d2 = (px - x) ** 2 + (py - y) ** 2
        keep = d2 <= radius ** 2
        for ox, oy in others:
            keep &= d2 <= (px - ox) ** 2 + (py - oy) ** 2
        best = float(self.z[jj[keep], ii[keep]].max()) if keep.any() else 0.0
        return max(best, self.height(x, y))


def main():
    if not NAMES.exists():
        raise SystemExit(f"{NAMES.relative_to(ROOT)} absent : lancer scripts/import_osm.sh")
    with open(NAMES, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["kind"] = KIND_FIX.get(row["osm"], row["kind"])
    dem = Dem(DEM)
    peaks = np.array([(float(r["x"]), float(r["y"])) for r in rows
                      if r["kind"] in FAMILIES["Peaks"]])

    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.LinearUnits.meters)
    root = UsdGeom.Scope.Define(stage, "/Names").GetPrim()
    stage.SetDefaultPrim(root)
    root.SetDocumentation(
        f"Toponymes OpenStreetMap (ODbL, © contributeurs OpenStreetMap), {len(rows)} lieux. "
        "Position sur le MNT Copernicus 30 m, exagération ×1.")

    used = Counter()
    per_family = Counter()
    for row in sorted(rows, key=lambda r: (r["kind"], r["name"])):
        family = FAMILY_OF.get(row["kind"], "Other")
        x, y = float(row["x"]), float(row["y"])
        if row["kind"] in FAMILIES["Peaks"]:
            # voisins assez proches pour couper le disque : à moins de 2 × PEAK_RADIUS
            d = np.hypot(peaks[:, 0] - x, peaks[:, 1] - y)
            others = peaks[(d > 0) & (d < 2 * PEAK_RADIUS)]
            elevation = dem.local_max(x, y, PEAK_RADIUS, others)
        else:
            elevation = dem.height(x, y)

        base = f"/Names/{family}/{prim_name(row['name'])}"
        used[base] += 1
        path = base if used[base] == 1 else f"{base}_{used[base]}"
        if per_family[family] == 0:
            UsdGeom.Scope.Define(stage, f"/Names/{family}")
        per_family[family] += 1

        xf = UsdGeom.Xform.Define(stage, path)
        xf.AddTranslateOp().Set(Gf.Vec3d(x, elevation, -y))
        prim = xf.GetPrim()
        prim.SetDisplayName(row["name"])
        for attr, type_, value in (
            ("name", Sdf.ValueTypeNames.String, row["name"]),
            ("kind", Sdf.ValueTypeNames.Token, row["kind"]),
            ("elevation", Sdf.ValueTypeNames.Float, round(elevation, 1)),
            ("areaKm2", Sdf.ValueTypeNames.Float, float(row["area_km2"] or 0)),
            ("osm", Sdf.ValueTypeNames.String, row["osm"]),
        ):
            prim.CreateAttribute(f"kerguelen:{attr}", type_, custom=True).Set(value)

    stage.GetRootLayer().Export(str(OUT))
    print(f"Écrit : {OUT.relative_to(ROOT)} ({len(rows)} lieux)")
    for family, n in per_family.most_common():
        print(f"  {family:9s} {n}")


if __name__ == "__main__":
    main()
