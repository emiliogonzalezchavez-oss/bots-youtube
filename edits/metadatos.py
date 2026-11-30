"""Título, descripción y hashtags de un edit para subirlo a Nightshift Garage (solo cuando el dueño lo aprueba).
Uso: python metadatos.py plan.json salida_info.json [--numero_serie N]
- Título corto con el nombre del coche + 1 emoji (sin texto dentro del video). Coches JDM: serie "JDM Legends #N".
- Descripción con el crédito CC BY del modelo, del pack de llantas y de la música (formato NCS).
- 3-5 hashtags relevantes.
El formato de salida es el que usa subir.py del repo bot-youtube: {titulo, descripcion, tags, video}."""
import argparse, json, os

ap = argparse.ArgumentParser()
ap.add_argument("plan"); ap.add_argument("salida"); ap.add_argument("--numero_serie", type=int, default=0)
ap.add_argument("--video", default="edit.mp4")
A = ap.parse_args()
p = json.load(open(A.plan))
aqui = os.path.dirname(os.path.abspath(__file__))
m = next((x for x in json.load(open(os.path.join(aqui, "modelos.json"))) if x["uid"] == p.get("modelo_uid")), {})
mus = p.get("musica_info") or {}
lugar = (p.get("hdri_nombre") or "")
noche = any(k in lugar for k in ("night", "moon", "lamp", "rooftop")) or p.get("escenario") == "estudio"
emoji = "🌙" if noche else ("🌅" if any(k in lugar for k in ("sunset", "evening", "road")) else "🔥")
titulo = f"{m.get('titulo') or m.get('nombre', 'Car')} {emoji}"
if m.get("jdm") and A.numero_serie:
    titulo += f" | JDM Legends #{A.numero_serie}"
tags = (m.get("tags") or ["caredit", "carsofyoutube", "shorts"])[:5]
artista, _, cancion = mus.get("nombre", "").partition(" - ")
lineas = [
    " ".join("#" + t for t in tags),
    "",
    f"🎵 Song: {artista} - {cancion} [NCS Release]" if mus.get("slug") else f"🎵 Music: {mus.get('nombre', '')}",
]
if mus.get("slug"):
    lineas += ["Music provided by NoCopyrightSounds", f"Free Download/Stream: https://ncs.io/{mus['slug']}"]
lineas += ["",
           f"🚗 3D model: \"{m.get('nombre', '')}\" by {m.get('autor', '?')} — {m.get('licencia', 'CC BY 4.0')}",
           f"https://sketchfab.com/3d-models/{p.get('modelo_uid', '')}",
           "🛞 Tires: \"[FREE] Sport Tire Pack\" by SDC — CC BY 4.0",
           "https://sketchfab.com/3d-models/07ffafa14c0348738edff992999511f9",
           "Models changed: custom paint, wheels, lighting and render in Blender."]
info = {"titulo": titulo[:100], "descripcion": "\n".join(lineas), "tags": tags + ["car edit", "cgi car", "blender"], "video": A.video}
json.dump(info, open(A.salida, "w"), indent=1, ensure_ascii=False)
print(json.dumps(info, ensure_ascii=False, indent=1))
