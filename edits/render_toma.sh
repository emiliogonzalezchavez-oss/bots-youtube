#!/usr/bin/env bash
# Uso (desde la raíz del repo): bash edits/render_toma.sh <argumentos de blender_edit.py>   -> salida/
# 22-dic-2026: Blender a veces se cae (crash) justo después de importar el glTF. Con "| tail" el paso salía OK con un
# mp4 de 48 bytes y el montaje fallaba ("moov atom not found"; Silvia 20261222-1831: 4 pedazos así).
# Ahora se valida la salida (mp4 completo con "moov", o jpg >= 1 KB) y se reintenta hasta 3 veces; si no, el job falla.
set -u
BLENDER="${BLENDER:-$HOME/blender/blender}"
valida() {   # 0 si salida/ tiene al menos un archivo y todos están completos
  python3 - <<'PY'
import glob, os, sys
fs = glob.glob("salida/*")
ok = bool(fs)
for f in fs:
    d = open(f, "rb").read()
    bueno = len(d) >= 1000 and (not f.endswith(".mp4") or b"moov" in d)
    print(f"  {f}: {len(d)} bytes {'OK' if bueno else 'MALO'}")
    ok = ok and bueno
sys.exit(0 if ok else 1)
PY
}
for n in 1 2 3; do
  rm -rf salida /tmp/blender.crash.txt
  "$BLENDER" -b -noaudio -P edits/blender_edit.py -- "$@" --out salida 2>&1 | grep -vE "^Fra:|Sample" | tail -40
  rc=${PIPESTATUS[0]}
  if valida; then ls -la salida; exit 0; fi
  echo "::warning::Blender falló o dejó la salida incompleta (intento $n de 3, código $rc)"
  [ -f /tmp/blender.crash.txt ] && head -40 /tmp/blender.crash.txt
done
echo "::error::Blender falló 3 veces"; exit 1
