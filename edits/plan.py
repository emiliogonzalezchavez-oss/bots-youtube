"""Plan del edit (estructura pedida por el dueño, 30-nov-2026):
- 15-18 s, música phonk/drift house 130-160 BPM; el fragmento EMPIEZA en el beat 1 de un compás y TERMINA al final
  de un compás (sin fade): al repetir, el loop cae en el beat 1.
- Drop entre los segundos 3 y 5 del fragmento, en el beat 1 de un compás (salto de graves más fuerte).
- 0-~0.8 s (2 beats): gancho = detalle con algo encendiéndose/moviéndose + push-in (nunca estático, nunca blanco/negro).
- Build-up: 3-4 detalles de ~2 beats (faro, rin, emblema, calavera, línea), sin enseñar el coche completo.
- Drop: reveal del coche completo 3/4 frontal bajo (la mejor toma), flash de 3 frames con fade + punch.
- Después: alternar abierta/detalle cada 1-2 beats (mínimo 0.4 s), 1-2 tomas especiales (órbita 90°, cenital girando).
- Último ~0.8 s: la misma toma del gancho AL REVÉS (la cámara regresa a la pose del frame 0 y las luces se apagan):
  el último frame = frame 0 -> loop sin salto.
- Todos los cortes en un beat (±1 frame a 30 fps). Nunca dos abiertas ni dos detalles iguales seguidos; dirección variada.
Uso: python plan.py musica.mp3 plan.json [--seg 16] [--esc estudio] [--color neutro] [--livery x] [--formato normal]
                                          [--popups 0] [--evitar a,b] [--hist edits/historial.json]
     python plan.py --puntaje musica.mp3 [--seg 16]   -> JSON con puntaje y si la canción cumple las reglas
"""
import argparse, json, math, os, random, sys
import librosa
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--puntaje", action="store_true")
ap.add_argument("mp3")
ap.add_argument("out", nargs="?")
ap.add_argument("--seg", type=float, default=16.0)
ap.add_argument("--esc", default="estudio")
ap.add_argument("--color", default="")
ap.add_argument("--livery", default="")
ap.add_argument("--formato", default="normal", help="normal | transformacion | dia_noche")
ap.add_argument("--popups", type=int, default=0)
ap.add_argument("--evitar", default="")
ap.add_argument("--hist", default="")
ap.add_argument("--semilla", type=int, default=None)
A = ap.parse_args()
FPS = 30
DMIN, DMAX = 15.0, 18.0
rnd = random.Random(A.semilla)
COLOR = A.color if A.color in ("neutro", "calido") else rnd.choice(["neutro", "calido"])   # nunca mono/teal

# ------------------------------------------------------------------ análisis de la canción
import shutil, subprocess, tempfile
_wav = None
if shutil.which("ffmpeg"):   # mismo decodificador que montar.sh: el beat cae donde el montaje lo pone (sin desfase de mp3)
    _wav = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", A.mp3, "-ac", "2", _wav], check=True)
SRC = _wav or A.mp3
y, sr = librosa.load(SRC, sr=22050, mono=True)
dur_total = len(y) / sr
tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time", tightness=120)
tempo = float(np.atleast_1d(tempo)[0]); beats = np.array(beats, dtype=float)
if tempo < 100 and len(beats) > 1:          # el detector agarró medio tempo: se meten los beats intermedios
    beats = np.sort(np.concatenate([beats, (beats[:-1] + beats[1:]) / 2])); tempo *= 2
elif tempo > 200:
    beats = beats[::2]; tempo /= 2
BPM_OK = 129.0 <= tempo <= 161.0           # 130-160 con el margen de error del detector
bl = 60.0 / tempo
rms = librosa.feature.rms(y=y)[0]; t_rms = librosa.times_like(rms, sr=sr)
S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
graves = S[librosa.fft_frequencies(sr=sr, n_fft=2048) < 150].sum(axis=0)
t_g = librosa.times_like(graves, sr=sr, hop_length=512)


def media(arr, t, a, b):
    m = (t >= a) & (t < b)
    return float(arr[m].mean()) if m.any() else 0.0


# beat 1 de cada compás (4/4): la fase con más golpe de graves
fuerza = np.array([media(graves, t_g, b - 0.05, b + 0.1) for b in beats])
fase = int(np.argmax([fuerza[p::4].mean() if len(fuerza[p::4]) else 0 for p in range(4)]))
downs = [i for i in range(len(beats)) if i % 4 == fase]

# saturación de la canción original (muestras pegadas al máximo)
y_raw, sr_raw = librosa.load(SRC, sr=None, mono=False)
y_raw = np.atleast_2d(y_raw)

mejor = None
for d in downs:                              # candidato a drop
    for nb_pre in (2, 3):
        i0 = d - 4 * nb_pre
        if i0 < 0:
            continue
        t0, td = beats[i0], beats[d]
        if not (3.0 <= td - t0 <= 5.0):
            continue
        # compases totales para quedar en 15-18 s (lo más cerca de --seg)
        opciones = [nb for nb in range(6, 16) if i0 + 4 * nb < len(beats) and DMIN <= beats[i0 + 4 * nb] - t0 <= DMAX]
        if not opciones:
            continue
        nb = min(opciones, key=lambda n: abs(beats[i0 + 4 * n] - t0 - A.seg))
        t_end = beats[i0 + 4 * nb]
        antes = media(graves, t_g, td - 4 * bl, td) + 1e-6
        salto = media(graves, t_g, td, td + 4 * bl) / antes
        # el golpe real: ningún beat a ±3 debe tener un salto (2 beats antes/después) más fuerte que este
        sj = lambda b: media(graves, t_g, b, b + 2 * bl) / (media(graves, t_g, b - 2 * bl, b) + 1e-6)
        vecinos = [sj(beats[k]) for k in range(max(0, d - 3), min(len(beats), d + 4)) if k != d]
        if vecinos and sj(td) < max(vecinos):
            continue
        e_desp = media(rms, t_rms, td, t_end)
        e_ini = media(rms, t_rms, t0, t0 + 1.0)
        e_fin = media(rms, t_rms, t_end - 1.0, t_end)
        e_drop = media(rms, t_rms, td, td + 4 * bl)
        compases = [media(rms, t_rms, beats[k], beats[min(k + 4, len(beats) - 1)]) for k in range(d, i0 + 4 * nb, 4)]
        db_ = lambda a, b: 20 * np.log10((a + 1e-9) / (b + 1e-9))
        inicio_ok = e_ini >= 0.45 * e_desp          # nada de intro lenta: el fragmento empieza con energía
        sin_fade = e_fin >= 0.7 * e_drop and min(compases) >= 0.5 * e_drop     # no se apaga ni cae a un bajón
        loop_ok = abs(db_(e_ini, e_fin)) <= 3.0     # al repetirse no se siente que la energía se cae
        ok_e = inicio_ok and sin_fade and loop_ok
        p = salto * e_desp * (1.0 if ok_e else 0.2)
        if mejor is None or p > mejor["p"]:
            mejor = dict(p=float(p), i0=i0, d=d, nb=nb, t0=float(t0), td=float(td), t_end=float(t_end), salto=float(salto),
                         inicio_ok=bool(inicio_ok), sin_fade=bool(sin_fade), loop_ok=bool(loop_ok), loop_db=float(round(db_(e_ini, e_fin), 1)))

if mejor is None:
    res = {"valida": False, "motivo": "no hay drop en beat 1 a 3-5 s con 15-18 s de compases completos", "tempo": round(tempo, 1)}
    if A.puntaje:
        print(json.dumps(res)); sys.exit()
    sys.exit(res["motivo"])

a, b = int(mejor["t0"] * sr_raw), int(mejor["t_end"] * sr_raw)
frag = y_raw[:, a:b]
clip_pct = float((np.abs(frag) >= 0.999).mean() * 100)
SATURADA = bool(clip_pct > 0.3)   # <=0.3% (limitado normal de un master de phonk) no se oye tras -14 LUFS; más = distorsión audible
valida = BPM_OK and mejor["inicio_ok"] and mejor["sin_fade"] and mejor["loop_ok"] and not SATURADA and mejor["salto"] >= 2.0   # drop fuerte (el dueño: SIEMPRE con drop fuerte)
info = {"valida": bool(valida), "puntaje": round(mejor["p"], 4), "tempo": round(tempo, 1), "bpm_ok": BPM_OK,
        "inicio": round(mejor["t0"], 3), "drop_s": round(mejor["td"] - mejor["t0"], 2), "duracion": round(mejor["t_end"] - mejor["t0"], 3),
        "salto_graves": round(mejor["salto"], 2), "inicio_con_energia": mejor["inicio_ok"], "sin_fade": mejor["sin_fade"],
        "loop_parejo": mejor["loop_ok"], "loop_db": mejor["loop_db"], "saturada": SATURADA, "clip_pct": round(clip_pct, 4)}
if A.puntaje:
    print(json.dumps(info)); sys.exit()

# ------------------------------------------------------------------ estructura en beats
i0, d, nb = mejor["i0"], mejor["d"], mejor["nb"]
T = [float(beats[i0 + k] - mejor["t0"]) for k in range(4 * nb + 1)]   # tiempo de cada beat dentro del fragmento
NB = 4 * nb
drop_b = d - i0
HOOK_B, REVEAL_B, FINAL_B = 2, 4, 2
pre = drop_b - HOOK_B                       # beats de build-up
build = [2] * (pre // 2)
if pre % 2:
    build[-1] += 1
while len(build) > 4:                       # 3-4 detalles de ~2 beats
    build[-2] += build[-1]; build.pop()
uno_ok = bl >= 0.4                          # 1 beat solo si dura >= 0.4 s
post_b = NB - drop_b - REVEAL_B - FINAL_B

hist = []
if A.hist and os.path.exists(A.hist):
    try:
        hist = json.load(open(A.hist))
    except Exception:
        hist = []
ult = hist[-1] if hist else {}
evitar = {x for x in A.evitar.split(",") if x}

HOOKS = ["faro_on", "calavera_on"] + (["popup"] if A.popups else [])   # sin rueda_lenta: rueda girando con el coche quieto = patina
DETALLES = ["faro", "rueda", "calavera", "linea"]   # "emblema" fuera: encuadraba la placa (texto) o la nariz negra
ABIERTAS = ["frente34", "perfil", "trasera", "frente"]
ESPECIALES = ["orbita90", "cenital_gira"] if A.esc == "estudio" else ["orbita90"]   # cenital con HDRI: piso estirado, coche flotando
DET_POST = list(DETALLES)   # sin rueda_gira (6-dic-2026: rueda girando con el coche quieto se ve como coche en hielo)
DESLIZA = {"faro", "calavera", "rueda", "emblema", "linea", "perfil", "trasera", "rueda_gira", "faro_on", "calavera_on", "rueda_lenta"}
# 6-dic-2026: de vuelta al look de nov (oscuro, color profundo, contraste): +0.1..+0.4 dejó los edits lavados y planos
EXPO = {"faro": -0.3, "faro_on": -0.3, "calavera": -0.5, "calavera_on": -0.5, "popup": -0.3, "perfil": -0.3,
        "linea": -0.15, "rueda": -0.15, "rueda_gira": -0.15, "rueda_lenta": -0.15}


def armar():
    # 26-dic-2026: coche sin luces que sirvan (faro_on y calavera_on en 'evitar', p. ej. Lexus SC430 con luces en el atlas): antes caía a
    # HOOKS y salía el gancho EVITADO (calavera apagada/plana). Ahora gancho = toma abierta con push-in (trasera/frente34, como el R34 subido).
    hooks = [h for h in HOOKS if h not in evitar and h != ult.get("gancho")] or [h for h in HOOKS if h not in evitar] \
        or [h for h in ("trasera", "frente34") if h not in evitar] or HOOKS
    hook = "popup" if A.popups else rnd.choice(hooks)   # los pop-ups subiendo y encendiéndose son el mejor gancho
    base_hook = {"faro_on": "faro", "calavera_on": "calavera", "rueda_lenta": "rueda", "popup": "faro"}.get(hook, hook)
    dets = [x for x in DETALLES if x not in evitar and x != base_hook]
    rnd.shuffle(dets)
    seq = [(hook, HOOK_B)] + [(dets[k % len(dets)], n) for k, n in enumerate(build)] + [("reveal34", REVEAL_B)]
    # después del drop: alternar abierta / detalle; 1-2 especiales; tomas de 1-2 beats (3 las especiales)
    resto, abierta, esp = post_b, False, [e for e in ESPECIALES if e not in evitar]   # tras el reveal (abierta) va un detalle
    rnd.shuffle(esp); esp = esp[:rnd.choice([1, 2])] if esp else []
    abiertas = [x for x in ABIERTAS if x not in evitar]; dpost = [x for x in DET_POST if x not in evitar]
    rnd.shuffle(abiertas); rnd.shuffle(dpost)
    ia = idt = 0
    post = []
    while resto > 0:
        if abierta and esp and resto >= 5 and rnd.random() < 0.5:
            nm, n = esp.pop(), 3
        elif abierta:
            nm, n = abiertas[ia % len(abiertas)], rnd.choice([2, 2, 2, 1] if uno_ok else [2]); ia += 1   # cada ~2 beats
        else:
            nm, n = dpost[idt % len(dpost)], rnd.choice([2, 2, 1] if uno_ok else [2]); idt += 1
        n = min(n, resto)
        if resto - n == 1 and not uno_ok:
            n = resto
        post.append((nm, n)); resto -= n; abierta = not abierta
    while esp:   # si no salió ninguna especial, reemplaza una abierta de 2+ beats
        for k, (nm, n) in enumerate(post):
            if nm in ABIERTAS and n >= 2:
                post[k] = (esp.pop(), n); break
        else:
            break
    if hook in ABIERTAS and post and post[-1][0] not in DETALLES and dpost:   # gancho abierto: antes del loop va un detalle (nunca 2 abiertas seguidas)
        prev = post[-2][0] if len(post) > 1 else ""
        post[-1] = (next((d for d in dpost if d != prev), dpost[0]), post[-1][1])
    seq += post + [(hook, FINAL_B)]
    return hook, seq


for intento in range(400):
    hook, seq = armar()
    tope = 3 if intento < 200 else 4   # con 'evitar' quedan pocos tipos de detalle: si no cabe en 3, se permite un 4o (otro ángulo y al revés)
    nombres = [s for s, _ in seq]
    from collections import Counter
    base = {"faro_on": "faro", "popup": "faro", "calavera_on": "calavera", "rueda_lenta": "rueda", "rueda_gira": "rueda"}
    cuenta = Counter(base.get(n, n) for n in nombres[:-1])     # el último es el loop (repite el gancho a propósito)
    if any(v > tope for k, v in cuenta.items() if k in ("faro", "calavera", "rueda", "linea")):   # máx 3 (o 4) y cada vez otro ángulo
        continue
    ab = set(ABIERTAS) | set(ESPECIALES) | {"reveal34"}
    malos = any(nombres[k] == nombres[k + 1] or (nombres[k] in ab and nombres[k + 1] in ab) for k in range(len(nombres) - 1))
    # 24-dic-2026: el tempo promedio puede dar >= 0.4 s por beat y aun así venir un beat suelto más corto (DANÇA DO VERÃO: 11 frames
    # = 0.367 s) -> el plan se caía en el assert de edits.yml. Se mide cada toma con los beats REALES, en frames ya redondeados.
    kb = [sum(n for _, n in seq[:i]) for i in range(len(seq) + 1)]
    corta = any(round(T[kb[i + 1]] * FPS) - round(T[kb[i]] * FPS) < math.ceil(0.4 * FPS) for i in range(len(seq)))
    if not malos and not corta and nombres != ult.get("tomas"):
        break
else:
    sys.exit("no salió una secuencia sin repetir detalles (máx 4 por tipo)")

# beats -> frames (cada corte en el frame más cercano a su beat: error <= medio frame)
shots, k = [], 0
direccion = False
for j, (nm, n) in enumerate(seq):
    a_t, b_t = T[k], T[k + n]
    fa, fb = round(a_t * FPS), round(b_t * FPS)
    k += n
    final = j == len(seq) - 1
    pre_drop = j <= len(build)
    s = {"name": nm, "frames": fb - fa, "fx": [], "exposure": EXPO.get(nm, -0.15) if A.esc == "estudio" else 0.0,
         "mov": 1.0 if j == 0 or final else (1.5 if pre_drop else 1.8), "sacudida": 0.004 if pre_drop else 0.012}
    vistos = sum(1 for x in shots if {"faro_on": "faro", "popup": "faro"}.get(x["name"], x["name"]) == {"faro_on": "faro", "popup": "faro"}.get(nm, nm))
    if not final and nm not in ("reveal34", "orbita90", "cenital_gira"):
        if vistos % 2 == 1:
            s["lado"] = "der"                            # 2a vez: desde el otro costado (otro ángulo); 4a: otro costado y al revés
        if vistos >= 2:
            s["invertir"] = not s.get("invertir", False)   # 3a vez: mismo lado que la 1a pero recorrido al revés
    if nm in DESLIZA and j not in (0,) and not final:
        direccion = not direccion
        s["invertir"] = direccion                      # alterna izquierda/derecha entre tomas seguidas
    if j == 0:
        s["luces"] = "enciende"; s["barrido_luz"] = True
        if nm == "rueda_lenta":
            s["rueda_rps"] = 0.4
    if final:                                          # loop: misma toma del gancho al revés, termina en la pose del frame 0
        s["invertir"] = True; s["luces"] = "apaga"; s["barrido_luz"] = True
        if nm == "rueda_lenta":
            s["rueda_rps"] = -0.4
    if nm == "rueda_gira":
        s["rueda_rps"] = 0.45
    if nm == "reveal34":
        s["fx"] = ["flash", "punch"]; s["barrido_luz"] = True
    if A.formato == "transformacion" and pre_drop:
        s["livery"] = "serie"
    if A.formato == "dia_noche":
        s["momento"] = "dia" if pre_drop else "noche"
        if pre_drop and j != 0:
            s["luces"] = "apagadas"
    shots.append(s)

dur = round(T[-1], 3)
bordes = np.cumsum([0] + [s["frames"] for s in shots]) / FPS
err = max(abs(bordes[i] - T[sum(n for _, n in seq[:i])]) for i in range(len(seq) + 1))
formula = {"duracion_s": dur, "frames": int(sum(s["frames"] for s in shots)), "drop_t": round(T[drop_b], 3), "tempo": round(tempo, 1),
           "compases": nb, "cortes": len(shots) - 1, "toma_min_s": round(min(s["frames"] for s in shots) / FPS, 3),
           "error_corte_frames": round(err * FPS, 2), "gancho_s": round(shots[0]["frames"] / FPS, 3),
           "flashes": sum("flash" in s["fx"] for s in shots), "loop": shots[0]["name"] == shots[-1]["name"], "color": COLOR}
# misma toma repetida = siempre otro ángulo (costado y/o sentido): antes la alternancia de dirección pisaba el "3a vez al revés"
_usados = {}
for s_ in shots[1:-1]:
    if s_["name"] in ("reveal34", "orbita90", "cenital_gira"):
        continue
    u_ = _usados.setdefault(s_["name"], set())
    for cambio in ("nada", "invertir", "lado", "invertir"):
        if cambio == "invertir":
            s_["invertir"] = not s_.get("invertir", False)
        elif cambio == "lado":
            if s_.get("lado") == "der": s_.pop("lado")
            else: s_["lado"] = "der"
        if (s_.get("lado"), bool(s_.get("invertir"))) not in u_:
            break
    u_.add((s_.get("lado"), bool(s_.get("invertir"))))
plan = {"fps": FPS, "music": A.mp3, "start": round(mejor["t0"], 4), "duracion": dur, "tempo": round(tempo, 1),
        "drop": formula["drop_t"], "escenario": A.esc, "color": COLOR, "formato": A.formato, "gancho": hook,
        "exposure": 0.0 if A.esc == "estudio" else 0.0, "hdri_rot": rnd.randint(0, 359), "superres": 1.0,   # 1.2x subía el render a ~5 h por edit (11 min por frame): no cabe
        "shots": shots, "formula": formula, "musica_analisis": info,
        "livery": A.livery or rnd.choice(["guards_red", "miami_blue", "verde_python", "amarillo", "morado", "naranja"])}
json.dump(plan, open(A.out, "w"), indent=1)
print(json.dumps(formula))
print(" | ".join(f"{s['name']}:{s['frames'] / FPS:.2f}s{'*' if s['fx'] else ''}{'<' if s.get('invertir') else ''}" for s in shots))
