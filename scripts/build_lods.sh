#!/usr/bin/env bash
# Niveaux de détail (LOD) du terrain : MNT, maillage USD et normal map par résolution,
# puis le fichier USD racine qui les réunit dans un variantSet « lod » (assemble_usd.py).
#
# Pour chaque résolution N (30, 60, 120, 600 m) :
#   data/processed/kerguelen_local_N.tif     MNT reprojeté depuis le .vrt (même -te)
#   output/terrain_lodN.usdc                 maillage (tif_to_usd.py)
#   output/kerguelen_normal_30_lodN.png      normal map du MNT 30 m pour ce maillage
#                                            (pas pour le LOD 30 : elle serait plate)
# Puis, pour chaque maillage adaptatif N:S[:C] de RTIN (défaut « 30:20:60 ») :
#   output/terrain_lodN_rtinS_cC.usdc        RTIN du MNT N m au seuil S m, côte au pas de
#                                            C m (tif_to_usd.py --rtin S --rtin-coast C ;
#                                            sans C : côte au pixel près, terrain_lodN_rtinS),
#                                            variant lodN_rtinS_cC
#   output/kerguelen_normal_30_<variant>.png sa normal map (dem_to_normalmap.py --mesh :
#                                            normales interpolées sur les triangles du RTIN)
# puis output/kerguelen.usda, la racine.
#
# Les fichiers existants sont gardés ; -f les recalcule tous. La racine n'est réécrite
# que si un fichier a été calculé (ou si elle manque).
# Usage : scripts/build_lods.sh [-f] [résolutions…]      ex. scripts/build_lods.sh 60 600
#         RTIN="30:20:60 120:20" scripts/build_lods.sh   (RTIN= : aucun RTIN)
set -euo pipefail
cd "$(dirname "$0")/.."

FORCE=0
if [[ "${1:-}" == "-f" ]]; then FORCE=1; shift; fi
if [[ $# -gt 0 ]]; then RES=("$@"); else RES=(30 60 120 600); fi
read -ra RTINS <<< "${RTIN-30:20:60}"

# La grille doit tomber juste sur l'emprise (180 x 195 km) et s'emboîter dans la grille
# 30 m : N divise 15 000 (PGCD de 180 000 et 195 000) et est un multiple de 30. Sinon
# gdalwarp élargit l'emprise et les UV ne s'alignent plus. Possibles : 30, 60, 120,
# 150, 300, 600, 750, 1500 (480 donnerait 406,25 lignes).
for N in "${RES[@]}" "${RTINS[@]%%:*}"; do
  if (( 15000 % N != 0 || N % 30 != 0 )); then
    echo "résolution $N m impossible : elle doit diviser 15000 et être un multiple de 30" >&2
    exit 1
  fi
done
PY=${PY:-.venv/bin/python}
T_SRS="+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m"
VRT=data/processed/kerguelen.vrt
DEM30=data/processed/kerguelen_local_30.tif

# BUILT=1 dès qu'un fichier est (re)calculé : la racine n'est réécrite que dans ce cas.
BUILT=0
todo() { [[ $FORCE == 1 || ! -e "$1" ]] && BUILT=1; }

# Le MNT 30 m sert à toutes les normal maps : il doit exister même si on ne demande pas
# le LOD 30. Les RTIN ont aussi besoin de leur MNT.
for N in $(printf "%s\n" 30 "${RES[@]}" "${RTINS[@]%%:*}" | sort -nu); do
  DEM=data/processed/kerguelen_local_$N.tif
  if todo "$DEM"; then
    echo "== MNT $N m"
    # Toujours depuis le .vrt (pas de double rééchantillonnage), -overwrite pour ne pas
    # garder une ancienne emprise.
    gdalwarp -q -overwrite -t_srs "$T_SRS" -te -90000 -85000 90000 110000 \
      -tr "$N" "$N" -r bilinear -dstnodata -9999 \
      -co COMPRESS=DEFLATE -co TILED=YES -co PREDICTOR=3 "$VRT" "$DEM"
  fi
done

for N in "${RES[@]}" "${RTINS[@]%%:*}"; do
  DEM=data/processed/kerguelen_local_$N.tif
  USD=output/terrain_lod$N.usdc
  if todo "$USD"; then
    echo "== maillage $N m"
    "$PY" scripts/tif_to_usd.py "$DEM" "$USD"
  fi
  NORMAL=output/kerguelen_normal_30_lod$N.png
  if [[ $N != 30 ]] && todo "$NORMAL"; then
    echo "== normal map 30 m pour le maillage $N m"
    "$PY" -W ignore scripts/dem_to_normalmap.py "$DEM30" "$DEM" "$NORMAL"
  fi
done

for NSC in "${RTINS[@]}"; do
  IFS=: read -r N S C <<< "$NSC"
  NAME=lod${N}_rtin$S COAST=()
  if [[ -n "$C" ]]; then NAME+=_c$C; COAST=(--rtin-coast "$C"); fi
  USD=output/terrain_$NAME.usdc
  if todo "$USD"; then
    echo "== maillage RTIN $N m, seuil $S m, côte ${C:-$N} m"
    "$PY" scripts/tif_to_usd.py "data/processed/kerguelen_local_$N.tif" "$USD" --rtin "$S" "${COAST[@]}"
  fi
  NORMAL=output/kerguelen_normal_30_$NAME.png
  if todo "$NORMAL"; then
    echo "== normal map 30 m pour le maillage $NAME"
    "$PY" -W ignore scripts/dem_to_normalmap.py "$DEM30" "data/processed/kerguelen_local_$N.tif" \
      "$NORMAL" --mesh "$USD"
  fi
done

if [[ $BUILT == 1 || ! -e output/kerguelen.usda ]]; then
  echo "== USD racine"
  "$PY" scripts/assemble_usd.py
fi
