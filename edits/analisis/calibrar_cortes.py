"""Compara detectores de cortes contra los cortes REALES (plan.json) de nuestros edits.
Uso: python calibrar_cortes.py video1.mp4 plan1.json [video2 plan2 ...]"""
import json, sys
import numpy as np
from scenedetect import detect, AdaptiveDetector, ContentDetector, HashDetector, HistogramDetector

pares = list(zip(sys.argv[1::2], sys.argv[2::2]))
dets = {
    "adaptive2.6(actual)": lambda: AdaptiveDetector(adaptive_threshold=2.6, min_scene_len=3),
    "adaptive1.8": lambda: AdaptiveDetector(adaptive_threshold=1.8, min_scene_len=3),
    "adaptive1.4": lambda: AdaptiveDetector(adaptive_threshold=1.4, min_scene_len=3),
    "content27": lambda: ContentDetector(threshold=27, min_scene_len=3),
    "content18": lambda: ContentDetector(threshold=18, min_scene_len=3),
    "content12": lambda: ContentDetector(threshold=12, min_scene_len=3),
    "hash0.30": lambda: HashDetector(threshold=0.30, min_scene_len=3),
    "hash0.22": lambda: HashDetector(threshold=0.22, min_scene_len=3),
    "histogram0.05": lambda: HistogramDetector(threshold=0.05, min_scene_len=3),
}
tot = {k: [0, 0, 0] for k in dets}   # aciertos, falsos, reales
for v, p in pares:
    plan = json.load(open(p))
    reales = np.cumsum([s["frames"] for s in plan["shots"]])[:-1]
    for k, mk in dets.items():
        sc = detect(v, mk(), show_progress=False)
        det = np.array([s[0].frame_num for s in sc[1:]])
        ok = sum(1 for r in reales if len(det) and np.min(np.abs(det - r)) <= 2)
        fal = sum(1 for d in det if np.min(np.abs(reales - d)) > 2)
        tot[k][0] += ok; tot[k][1] += fal; tot[k][2] += len(reales)
        print(f"{v[-20:]:20} {k:20} reales={len(reales)} detectados={len(det)} aciertos={ok} falsos={fal}", flush=True)
print("\nTOTAL")
for k, (ok, fal, n) in tot.items():
    print(f"{k:20} encuentra {ok}/{n} ({100*ok/n:.0f}%)  falsos={fal}")
