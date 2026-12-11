"""Verificación automática de un edit terminado (falla si algo crítico no cumple).
Uso: python verificar_edit.py edit.mp4 plan.json  -> imprime CHECK ... y guarda <edit>_checks.json, <edit>_frame0.jpg, <edit>_ultimo.jpg"""
import json, os, subprocess, sys
import numpy as np

mp4, planf = sys.argv[1], sys.argv[2]
plan = json.load(open(planf)); fps = plan.get("fps", 30)
base = mp4[:-4]
W, H = 135, 240


def frames(gray=True):
    fmt, ch = ("gray", 1) if gray else ("rgb24", 3)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", mp4, "-vf", f"scale={W}:{H},format={fmt}", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, ch).astype(np.float32)


g = frames()[..., 0]
rgb = frames(False)
n = len(g)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                           capture_output=True, text=True).stdout)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-vf", "select=eq(n\\,0)", "-frames:v", "1", base + "_frame0.jpg"], check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.1", "-i", mp4, "-frames:v", "1", "-update", "1", base + "_ultimo.jpg"], check=True)
t = open(os.devnull)
ln = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", mp4, "-af", "loudnorm=I=-14:TP=-1:LRA=7:print_format=json", "-f", "null", "-"],
                    capture_output=True, text=True).stderr
j = json.loads(ln[ln.rindex("{"):ln.rindex("}") + 1])
I, TP = float(j["input_i"]), float(j["input_tp"])

# frames del flash permitido (primeros 3 frames de la toma con "flash")
flash_ok = set()
f0 = 0
for s in plan["shots"]:
    if "flash" in s.get("fx", []):
        flash_ok |= set(range(f0, f0 + 5))
    f0 += s["frames"]
alto = [float(np.percentile(g[i], 99)) for i in range(n)]   # brillo de la zona más clara: una luz/LED encendido lo sube
blancos = [i for i in range(n) if g[i].mean() > 235 and g[i].std() < 15 and i not in flash_ok]
# negro de verdad = oscuro Y sin ninguna luz clara (una calavera/faro encendido salva el frame aunque el coche esté oscuro)
negros = [i for i in range(n) if g[i].mean() < 6 and alto[i] < 60]
dif = np.abs(np.diff(g, axis=0)).mean(axis=(1, 2))
quieto = float((dif < 0.6).mean() * 100)
mx_, mn_ = rgb.max(axis=3), rgb.min(axis=3)
sat = float(((mx_ - mn_) / np.maximum(mx_, 1))[mx_ > 30].mean())
loop = float(np.abs(g[-1] - g[0]).mean())
# audio: drop alineado con el reveal, loop con la misma energía, sin fade
raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", mp4, "-ac", "1", "-ar", "22050", "-f", "f32le", "-"], capture_output=True, check=True).stdout
au = np.frombuffer(raw, np.float32); SR = 22050; HOP = 110      # 5 ms
env_ = lambda x: np.sqrt((x[: len(x) // HOP * HOP].reshape(-1, HOP) ** 2).mean(1) + 1e-12)
Yf = np.fft.rfft(au); Yf[np.fft.rfftfreq(len(au), 1 / SR) > 150] = 0
eb = env_(np.fft.irfft(Yf, len(au))); ea = env_(au)
dbm = lambda a, b: 20 * np.log10(ea[int(a / 0.005):max(int(a / 0.005) + 1, int(b / 0.005))].mean() + 1e-9)
f_rev = None; f0_ = 0
for s_ in plan["shots"]:
    if s_["name"] == "reveal34":
        f_rev = f0_ / fps; break
    f0_ += s_["frames"]
drop_err = None
if f_rev is not None:   # el golpe de graves más fuerte cerca del reveal (ventanas de 0.3 s antes/después)
    w = 60; m_ = np.convolve(eb, np.ones(w) / w, "same")
    cand = [(m_[i + w // 2] / (m_[i - w // 2] + 1e-9), i * 0.005) for i in range(w, len(m_) - w)
            if abs(i * 0.005 - f_rev) <= 1.2]
    drop_t = max(cand)[1] if cand else f_rev
    drop_err = round(drop_t - f_rev, 3)
dur_a = len(ea) * 0.005
loop_db = round(float(dbm(0, 1.0) - dbm(dur_a - 1.0, dur_a)), 1)
fade_db = round(float(dbm(dur_a - 1.5, dur_a) - dbm(f_rev or 3.5, (f_rev or 3.5) + 2.0)), 1)
F = plan.get("formula", {})
checks = {
    "duracion 15-20 s": (15.0 <= dur <= 20.0, round(dur, 3)),
    "frame 0 no blanco/negro y con detalle": ((g[0].mean() < 230 and g[0].std() > 8 and (g[0].mean() > 20 or alto[0] >= 60)), f"media {g[0].mean():.0f} std {g[0].std():.0f} alto {alto[0]:.0f}"),
    "sin frames blancos fuera del flash": (not blancos, blancos[:10]),
    "sin frames negros": (not negros, negros[:10]),
    "loop: ultimo frame = frame 0": (loop < 14, round(loop, 2)),
    "audio -14 LUFS (+-1)": (abs(I + 14) <= 1.0, I),
    "true peak <= -1 dBTP": (TP <= -1.0, TP),
    "movimiento: frames casi quietos < 25%": (quieto < 25, round(quieto, 1)),
    "color (no blanco y negro)": (sat > 0.08, round(sat, 3)),
    "toma minima >= 0.4 s": (F.get("toma_min_s", 1) >= 0.4, F.get("toma_min_s")),
    "cortes en beat (+-1 frame)": (F.get("error_corte_frames", 0) <= 1.0, F.get("error_corte_frames")),
    "gancho 0.5-1 s": (0.5 <= F.get("gancho_s", 0.7) <= 1.0, F.get("gancho_s")),
    "flash solo en el drop (<=1)": (F.get("flashes", 0) <= 1, F.get("flashes")),
    "drop de la música = corte del reveal (+-0.12 s)": (drop_err is None or abs(drop_err) <= 0.12, drop_err),
    "loop de audio parejo (inicio vs final, +-3 dB)": (abs(loop_db) <= 3.0, loop_db),
    "sin fade: final >= drop -4 dB": (fade_db >= -4.0, fade_db),
}
if os.path.exists("exposicion.json"):
    ex = json.load(open("exposicion.json"))
    checks["tomas con exposicion corregida"] = (True, {k: v for k, v in ex.items() if abs(v["gamma"] - 1) > 0.04})
mal = [k for k, (ok, _) in checks.items() if not ok]
for k, (ok, v) in checks.items():
    print(f"CHECK {'OK ' if ok else 'MAL'} {k}: {v}")
json.dump({k: {"ok": bool(ok), "valor": v} for k, (ok, v) in checks.items()}, open(base + "_checks.json", "w"), indent=1, default=str)
if mal:
    sys.exit("FALLÓ LA VERIFICACIÓN: " + "; ".join(mal))
print("VERIFICACION OK")
