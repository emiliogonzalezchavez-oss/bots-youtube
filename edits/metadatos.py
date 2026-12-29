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
mus = dict(p.get("musica_info") or {})
if not mus.get("slug"):   # planes viejos: buscar la canción en musica.json por nombre o por URL
    for x in json.load(open(os.path.join(aqui, "musica.json"))):
        if x["nombre"] == mus.get("nombre") or x["mp3"] == p.get("musica_url"):
            mus.update(slug=x["slug"], nombre=x["nombre"])
lugar = (p.get("hdri_nombre") or "")
noche = any(k in lugar for k in ("night", "moon", "lamp", "rooftop")) or p.get("escenario") == "estudio"
emoji = "🌙" if noche else ("🌅" if any(k in lugar for k in ("sunset", "evening", "road")) else "🔥")
COLOR = {"camaleon": "Chameleon", "nardo_mate": "Matte Nardo", "satin_morado": "Satin Purple", "cromo_negro": "Black Chrome", "guards_red": "Guards Red", "verde_python": "Python Green", "miami_blue": "Miami Blue", "gulf": "Gulf", "amarillo": "Yellow",
         "morado": "Purple", "morado_oro": "Purple & Gold", "negro_oro": "Black & Gold", "naranja": "Orange", "gt3_blanco": "White",
         "rojo_blanco": "Red & White", "negro_mate": "Matte Black", "oro": "Gold", "naranja_bronce": "Orange & Bronze", "blanco_bronce": "White & Bronze"}
color = COLOR.get(p.get("livery", ""), "")   # distingue el mismo coche con otra pintura (AE86 panda: el clásico, sin color)
import re
def limpiar_titulo(t):
    """26-dic-2026: el título de Sketchfab traía basura ("Lexus SC GT500 | www.vecarz.com", "( FREE ) ...", "Rigged Blender")
    y salió así en YouTube. Quita URLs/dominios, etiquetas de Sketchfab y separadores sueltos."""
    t = re.sub(r"(https?://\S+|www\.\S+|\b\S+\.(com|net|org|io|ru)\b)", " ", t, flags=re.I)
    # 29-dic-2026: "Honda Civic Type R -98 (Free Asset)" salió como "-98 ( Asset)": quitar el paréntesis ENTERO si trae una etiqueta
    t = re.sub(r"[\(\[][^\)\]]*\b(free|rigged|low ?poly|game ?ready|wip|asset|model|3d)\b[^\)\]]*[\)\]]", " ", t, flags=re.I)
    t = re.sub(r"\b(free|rigged|blender|low ?poly|game ?ready|sketchfab|download|asset)\b", " ", t, flags=re.I)
    t = re.sub(r"[\(\[]\s*[\)\]]", " ", t)                      # paréntesis vacíos que hayan quedado
    t = re.sub(r"(?<=[A-Za-z])\s+-(\d{2})\b", r" '\1", t)       # "Type R -98" -> "Type R '98"
    t = re.sub(r"\s+", " ", t).strip(" |-–—_:,·")
    t = re.sub(r"(\s*[|\-–—]\s*)+$", "", t).strip()
    return t
titulo = f"{limpiar_titulo(m.get('titulo') or '') or limpiar_titulo(m.get('nombre', '')) or 'Car'}{' ' + color if color else ''} {emoji}"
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
info = {"titulo": titulo[:100], "descripcion": "\n".join(lineas), "tags": tags + ["car edit", "cgi car", "blender"], "ruta": A.video}
json.dump(info, open(A.salida, "w"), indent=1, ensure_ascii=False)
print(json.dumps(info, ensure_ascii=False, indent=1))
