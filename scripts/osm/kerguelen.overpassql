/*
  Requête Overpass (https://overpass-api.de) : archipel des Kerguelen.
  Lancée par scripts/download_osm.sh. Données © contributeurs OpenStreetMap, ODbL.

  Récupère tout ce qui porte un nom (lieux, sommets, caps, baies, lacs, rivières…),
  plus tous les glaciers et plans d'eau, même sans nom (pour caler la neige et valider
  les lacs détectés dans le MNT).
*/
[out:xml][timeout:300];

// Boîte englobante (sud, ouest, nord, est) en degrés : l'archipel et ses îlots.
(
  nwr["name"](-49.9,68.3,-48.4,70.7);
  nwr["natural"="glacier"](-49.9,68.3,-48.4,70.7);
  nwr["natural"="water"](-49.9,68.3,-48.4,70.7);
);

// « ._ » = le résultat précédent ; « > » = descendre vers les membres (les ways d'une
// relation, les nœuds d'un way), sans quoi on n'aurait pas les géométries.
(._; >;);

// Une seule sortie, triée par identifiant (nœuds, puis ways, puis relations) : c'est
// l'ordre qu'attend le pilote OSM de GDAL (« out skel qt » le casserait).
out body;
