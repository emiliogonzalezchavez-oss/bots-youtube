#!/usr/bin/env bash
# Une las tomas (cada una partida en pedazos), flash/punch del drop, corrige exposición por toma (red de seguridad),
# grading único para todo el video, aberración solo en orillas, grano fino, sharpen leve, escala a 1080x1920
# y mete la música normalizada a -14 LUFS / -1 dBTP (2 pasadas, sin fade: el fragmento ya acaba en un compás).
# Uso: bash montar.sh plan.json carpeta_tomas salida.mp4
set -euo pipefail
PLAN=$1; DIR=$2; OUT=$3
AQUI=$(cd "$(dirname "$0")" && pwd)
python3 - "$PLAN" "$DIR" <<'PY'
import json, os, subprocess, sys, glob
import numpy as np
plan = json.load(open(sys.argv[1])); d = sys.argv[2]; fps = plan["fps"]
lista = open("lista.txt", "w"); expo = {}
for i, s in enumerate(plan["shots"]):
    partes = sorted(glob.glob(f"{d}/toma_{i:02d}_*.mp4"))
    if not partes:
        sys.exit(f"FALTA la toma {i} ({s['name']}): no se monta un edit incompleto")
    with open(f"p{i}.txt", "w") as f:
        f.writelines(f"file '{p}'\n" for p in partes)
    # exposición: mediana de los pixeles del coche (fondo negro fuera) -> gamma para dejarla en ~85/255
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"p{i}.txt", "-vf",
                          "select='not(mod(n,3))',scale=270:480,format=gray", "-vsync", "0", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    px = np.frombuffer(raw, np.uint8)
    suj = px[px > 12]
    med = float(np.median(suj)) if suj.size > 1000 else 85.0
    p95 = float(np.percentile(suj, 95)) if suj.size > 1000 else 255.0
    g = 1.0
    # 6-dic-2026: el dueño vio los edits "lavados" (subirlos a ~85 los dejó planos y grises). Look de antes: oscuro y con contraste.
    # Solo se rescatan tomas casi negras (<30 -> 40) y se bajan las quemadas (>170 -> 150).
    # 25-dic-2026: en la cenital el piso gris (>12) es casi todo el cuadro -> mediana 20 aunque el coche esté bien expuesto (p95 191);
    # el gamma 1.37 dejó el rojo SALMÓN (R34 GT500). Solo se rescata si la toma entera es oscura (p95 < 120).
    if med < 30 and p95 < 120:
        g = min(1.4, np.log(med / 255) / np.log(40 / 255))
    elif med > 170:
        g = max(0.75, np.log(med / 255) / np.log(150 / 255))
    expo[s["name"] + f"_{i}"] = {"mediana": round(med, 1), "gamma": round(float(g), 3), "p95": round(p95, 1), "quemado_pct": round(float((px >= 252).mean() * 100), 3)}
    vf = []
    if abs(g - 1) > 0.04:
        vf.append(f"eq=gamma={g:.3f}")
    W, H = (round(1080 * plan.get("superres", 1) / 2) * 2, round(1920 * plan.get("superres", 1) / 2) * 2)
    if "punch" in s.get("fx", []):   # golpe de zoom: entra al 112% y regresa al 100% en 6 frames
        vf.append(f"zoompan=z='if(lte(on,6),1.12-0.02*on,1)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={fps}")
    if "flash" in s.get("fx", []):   # flash blanco de 4 frames que se desvanece (se lee como flash, no como glitch)
        vf.append(f"fade=t=in:st=0:d={4 / fps:.4f}:color=white")
    vf.append("format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"p{i}.txt",
                    "-vf", ",".join(vf), "-r", str(fps), "-c:v", "libx264", "-preset", "medium", "-crf", "12", f"s{i:02d}.mp4"], check=True)
    lista.write(f"file 's{i:02d}.mp4'\n")
lista.close()
json.dump(expo, open("exposicion.json", "w"), indent=1)
print("EXPOSICION", json.dumps(expo))
PY
ffmpeg -y -loglevel error -f concat -safe 0 -i lista.txt -c copy tomas.mp4
read MUSIC START DURP COLOR < <(python3 -c "import json;p=json.load(open('$PLAN'));print(p['music'],p['start'],p.get('duracion',0),p.get('color','neutro'))")
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 tomas.mp4)
# el audio dura EXACTO lo que dicen los compases del plan (si las tomas difieren > 1 frame, algo está mal)
python3 -c "import sys;d,p=float('$DUR'),float('$DURP');sys.exit(0 if p==0 or abs(d-p)<=1.5/30 else f'tomas {d:.3f}s vs plan {p:.3f}s')"
[ "$DURP" != "0" ] && DUR=$DURP
# 28-dic-2026: coche blanco + rines grises + estudio negro con grade neutro = video casi blanco y negro (Civic EK9: color 0.044,
# verificar_edit lo frenó). Si las tomas casi no tienen color, se usa el grade calido (el look de nov) en vez de neutro.
if [ "$COLOR" != "calido" ]; then
  SAT0=$(python3 - <<'PY'
import subprocess, numpy as np
raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "tomas.mp4", "-vf", "select='not(mod(n,3))',scale=108:192,format=rgb24",
                      "-vsync", "0", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
rgb = np.frombuffer(raw, np.uint8).reshape(-1, 192, 108, 3).astype(np.float32)
mx, mn = rgb.max(axis=3), rgb.min(axis=3)
print(round(float(((mx - mn) / np.maximum(mx, 1))[mx > 30].mean()), 3) if (mx > 30).any() else 0.0)
PY
)
  if python3 -c "import sys;sys.exit(0 if float('$SAT0') < 0.10 else 1)"; then echo "COLOR auto: tomas casi sin color (sat $SAT0) -> calido"; COLOR=calido; else echo "COLOR $COLOR (sat tomas $SAT0)"; fi
fi
case "$COLOR" in
  calido) GRADE="colorbalance=rm=0.05:bm=-0.04:rh=0.08:bh=-0.06,eq=contrast=1.10:saturation=1.15" ;;   # = look de nov (el que gustó)
  *)      GRADE="eq=contrast=1.08:saturation=1.12" ;;   # neutro (mono/teal ya no existen: el color nunca se pierde)
esac
TRIM="atrim=start=$START:duration=$DUR,asetpts=PTS-STARTPTS"
# 1a pasada: medir el fragmento exacto
ffmpeg -hide_banner -nostats -i "$MUSIC" -af "$TRIM,loudnorm=I=-14:TP=-1:LRA=7:print_format=json" -f null - 2> ln1.txt
read MI MTP MLRA MTH OFF < <(python3 - <<'PY'
import json, re
t = open("ln1.txt").read(); j = json.loads(t[t.rindex("{"):t.rindex("}") + 1])
c = lambda v, a, b: max(a, min(b, float(v)))   # rangos válidos de loudnorm (audio absurdo no lo rompe)
print(c(j["input_i"], -99, 0), c(j["input_tp"], -99, 99), c(j["input_lra"], 0, 99), c(j["input_thresh"], -99, 0), c(j["target_offset"], -99, 99))
PY
)
echo "AUDIO original: I=$MI LUFS TP=$MTP dBTP LRA=$MLRA"
# máscara radial para la aberración cromática (0 en el centro, sube solo en las orillas)
W=1080; H=1920
ffmpeg -y -loglevel error -f lavfi -i "color=black:s=${W}x${H}:d=1" -frames:v 1 \
  -vf "format=gray,geq=lum='clip(255*(hypot(X-W/2\,Y-H/2)/hypot(W/2\,H/2)-0.7)/0.3\,0\,255)'" mascara.png
mezclar() {   # $1 = TP objetivo
  ffmpeg -y -loglevel error -i tomas.mp4 -i "$MUSIC" -loop 1 -i mascara.png -filter_complex \
  "[0:v]scale=${W}:${H}:flags=lanczos,$GRADE,format=gbrp,split=2[b][c];[c]rgbashift=rh=-1:bh=1[ca];[2:v]format=gbrp[m];[b][ca][m]maskedmerge,vignette=PI/5,curves=all='0/0.016 1/1',unsharp=5:5:0.4:5:5:0,noise=alls=5:allf=t+u,format=yuv420p[v];
   [1:a]$TRIM,loudnorm=I=-14:TP=$1:LRA=7:measured_I=$MI:measured_TP=$MTP:measured_LRA=$MLRA:measured_thresh=$MTH:offset=$OFF:linear=true,aresample=48000[a]" \
  -map "[v]" -map "[a]" -t "$DUR" -c:v libx264 -preset slow -crf 15 -maxrate 19M -bufsize 38M -profile:v high -pix_fmt yuv420p \
  -c:a aac -b:a 320k -movflags +faststart "$OUT"
}
mezclar -1
# 3a pasada: medir el resultado (AAC puede subir el pico): si pasa de -1 dBTP se rehace con margen
ffmpeg -hide_banner -nostats -i "$OUT" -af loudnorm=I=-14:TP=-1:LRA=7:print_format=json -f null - 2> ln2.txt
TPF=$(python3 -c "t=open('ln2.txt').read();import json;print(json.loads(t[t.rindex('{'):t.rindex('}')+1])['input_tp'])")
if python3 -c "import sys;sys.exit(0 if float('$TPF')>-1.0 else 1)"; then echo "pico $TPF > -1: rehago con TP -1.5"; mezclar -1.5; fi
ffmpeg -y -loglevel error -i "$OUT" -vf "fps=2,scale=216:-1,tile=8x4" -frames:v 1 "${OUT%.mp4}_hoja.jpg"
python3 "$AQUI/verificar_edit.py" "$OUT" "$PLAN"
echo "LISTO $OUT ($DUR s, color $COLOR)"
