#!/usr/bin/env bash
# Baja un modelo de Sketchfab (necesita el secret SKETCHFAB_TOKEN). Uso: bash bajar_modelo.sh <uid> <carpeta>
set -euo pipefail
UID_M=$1; DIR=$2; mkdir -p "$DIR"
# 25-dic-2026: Sketchfab responde 429 si varios jobs bajan a la vez (modelo vacío -> Blender: "min() arg is an empty sequence")
J=""
for n in 1 2 3 4 5 6; do
  J=$(curl -sf -H "Authorization: Token $SKETCHFAB_TOKEN" "https://api.sketchfab.com/v3/models/$UID_M/download") && [ -n "$J" ] && break
  J=""; echo "Sketchfab no respondió (intento $n de 6), espero" >&2; sleep $((n * ${ESPERA:-15} + RANDOM % 10))
done
[ -n "$J" ] || { echo "Sketchfab: no se pudo bajar $UID_M tras 6 intentos" >&2; exit 1; }
GLB=$(echo "$J" | python3 -c "import sys,json;d=json.load(sys.stdin);print((d.get('glb') or {}).get('url',''))")
if [ -n "$GLB" ]; then
  curl -sfL "$GLB" -o "$DIR/modelo.glb"; echo "$DIR/modelo.glb"
else
  URL=$(echo "$J" | python3 -c "import sys,json;print(json.load(sys.stdin)['gltf']['url'])")
  curl -sfL "$URL" -o "$DIR/m.zip"; unzip -q -o "$DIR/m.zip" -d "$DIR"; ls "$DIR"/*.gltf | head -1
fi
