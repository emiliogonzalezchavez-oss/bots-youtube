"""Vistas de cada canción en YouTube (subida oficial de NoCopyrightSounds) -> campo "vistas" en musica.json.
Sirve para elegir la canción MÁS FAMOSA que cumpla las reglas. Usa YT_API_KEY (search ~100 unidades por canción)."""
import json, os, re, urllib.parse, urllib.request
KEY = os.environ["YT_API_KEY"]
NCS = "UC_aEa8K-EOJ3D6gOs7HcyNg"


def api(ep, **q):
    q["key"] = KEY
    with urllib.request.urlopen(f"https://www.googleapis.com/youtube/v3/{ep}?" + urllib.parse.urlencode(q), timeout=30) as r:
        return json.load(r)


def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


M = json.load(open("edits/musica.json"))
for m in M:
    artista, _, titulo = m["nombre"].partition(" - ")
    mejor = None
    for canal in (NCS, None):
        q = dict(part="snippet", q=f"{titulo} {artista.split(',')[0]}", type="video", maxResults=10)
        if canal:
            q["channelId"] = canal
        items = api("search", **q).get("items", [])
        a1 = norm(artista.split(",")[0])[:6]   # el artista también debe salir (FAVELA != MONTAGEM FAVELA)
        ids = [i["id"]["videoId"] for i in items if norm(titulo)[:12] in norm(i["snippet"]["title"]) and a1 in norm(i["snippet"]["title"])]
        if ids:
            st = api("videos", part="statistics,snippet", id=",".join(ids[:10])).get("items", [])
            st = [s for s in st if canal or "nocopyrightsounds" in norm(s["snippet"]["channelTitle"])]
            if st:
                mejor = max(st, key=lambda s: int(s["statistics"].get("viewCount", 0)))
                break
    m["vistas"] = int(mejor["statistics"].get("viewCount", 0)) if mejor else 0
    m["youtube"] = f"https://youtu.be/{mejor['id']}" if mejor else ""
    print(f"{m['vistas']:>12,}  {m['nombre']}  {m['youtube']}")
json.dump(M, open("edits/musica.json", "w"), indent=1, ensure_ascii=False)
