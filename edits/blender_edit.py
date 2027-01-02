"""Edit de coche estilo comercial de estudio (Blender, headless, Cycles CPU).

Uso:
  blender -b -P edits/blender_edit.py -- --car modelo.glb --plan plan.json --shot 0 --out salida/ [--still]

REGLAS DE CALIDAD (no negociables):
- Nunca modelar el coche con primitivas. Solo modelos profesionales importados que pasaron la revisión
  (ver edits/modelos.json, campo "aprobado"). Si un modelo no se ve real en el still de prueba, NO se usa.
- Look de estudio: fondo negro infinito, piso oscuro semibrillante, softboxes grandes que dibujan
  las líneas de la carrocería, luces del coche encendidas.
- Cámara lenta y cinematográfica (50-100 mm, f/2.8-4, desenfoque), tomas de detalle; el coche quieto.
- Render: 1080x1920, Cycles con muchos samples + OpenImageDenoise, AgX.
"""
import argparse, json, math, os, sys
import bpy
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--car", required=True)
ap.add_argument("--plan", required=True)
ap.add_argument("--shot", type=int, default=0)
ap.add_argument("--out", required=True)
ap.add_argument("--front", default="auto", help="+X -X +Y -Y o auto")
ap.add_argument("--girar", action="store_true", help="girar 180° (frente detectado al revés)")
ap.add_argument("--samples", type=int, default=128)
ap.add_argument("--tira", default="", help="k/n: renderiza solo la franja horizontal k de n (fotos HD repartidas en varios jobs)")
ap.add_argument("--still", action="store_true", help="1 frame a resolución completa (revisión de calidad)")
ap.add_argument("--uid", default="", help="uid de Sketchfab (para los overrides de materiales en modelos.json)")
ap.add_argument("--dump", action="store_true", help="solo lista materiales de luces/vidrios y sale")
ap.add_argument("--rango", default="", help="frames a renderizar, ej. 13-24 (para repartir una toma en varios servidores)")
A = ap.parse_args(argv)
PLAN = json.load(open(A.plan))
SHOT = PLAN["shots"][A.shot]
FPS = PLAN.get("fps", 30)
N = SHOT["frames"]
LARGO = 4.6  # todos los coches se escalan a 4.6 m de largo

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, N


def link(ob):
    sc.collection.objects.link(ob)
    return ob


def empty(name, loc=(0, 0, 0), parent=None):
    e = link(bpy.data.objects.new(name, None))
    e.location = loc
    e.parent = parent
    return e


def meshes(objs):
    return [o for o in objs if o.type == "MESH"]


def bbox_robusto(objs, q=0.4):
    """bbox ignorando antenas, espejos sueltos y basura: percentiles de los vértices"""
    import numpy as np
    pts = []
    for o in meshes(objs):
        n = len(o.data.vertices)
        if n == 0:
            continue
        co = np.empty(n * 3, dtype=np.float32); o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        if n > 20000:
            co = co[np.random.default_rng(0).choice(n, 20000, replace=False)]
        M = np.array(o.matrix_world)
        pts.append(co @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(pts)
    lo, hi = np.percentile(P, q, axis=0), np.percentile(P, 100 - q, axis=0)
    return Vector(lo.tolist()), Vector(hi.tolist())


def bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in meshes(objs) for c in o.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


# ------------------------------------------------------------------ importar el coche
ext = os.path.splitext(A.car)[1].lower()
if ext in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=A.car)
elif ext == ".fbx":
    bpy.ops.import_scene.fbx(filepath=A.car)
objs = list(sc.objects)

# Quitar lo que no es el coche: pisos, sombras falsas, fondos, cámaras y luces del autor
BASURA = ("ground", "floor", "shadow", "backdrop", "background", "studio", "cyclorama", "skydome", "piso")
for o in list(objs):
    if o.type in ("CAMERA", "LIGHT") or (o.type == "MESH" and any(b in o.name.lower() for b in BASURA)):
        objs.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()
mn, mx = bbox(objs)
big = max(mx - mn)
for o in list(meshes(objs)):  # placas enormes y planas = piso del autor
    a, b = bbox([o])
    d = b - a
    if d.z < 0.01 * max(d.x, d.y) and max(d.x, d.y) > 0.8 * big:
        objs.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)

car = empty("CarRig")
bpy.context.view_layer.update()
for o in objs:
    if o.parent is None:
        mw = o.matrix_world.copy()
        o.parent = car
        o.matrix_parent_inverse = Matrix()
        o.matrix_world = mw
bpy.context.view_layer.update()

# Orientación: el largo es el eje horizontal más grande; el frente se detecta por los faros
mn, mx = bbox_robusto(objs)
dims = mx - mn
eje = "X" if dims.x >= dims.y else "Y"
front = A.front
if front == "auto":
    c = (mn + mx) / 2
    def txt(o):
        return (o.name + " " + " ".join(s.material.name for s in o.material_slots if s.material)).lower()
    heads = [o for o in meshes(objs) if any(k in txt(o) for k in ("headl", "head_l", "headlight", "head light", "faro"))]
    if heads:
        a, b = bbox(heads)
        hv = (a + b) / 2 - c
        front = ("+" if (hv.x if eje == "X" else hv.y) > 0 else "-") + eje
    else:
        front = "+" + eje
ang = {"+X": 0, "-X": math.pi, "+Y": math.pi / 2, "-Y": -math.pi / 2}[front] + (math.pi if A.girar else 0)
center = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
car.matrix_world = Matrix.Rotation(-ang, 4, "Z") @ Matrix.Translation(-center)
bpy.context.view_layer.update()
mn, mx = bbox_robusto(objs)
k = LARGO / (mx.x - mn.x)
car.matrix_world = Matrix.Scale(k, 4) @ car.matrix_world
bpy.context.view_layer.update()
mn, mx = bbox_robusto(objs)
# Llantas apoyadas en el piso: se usa lo más bajo de las LLANTAS (no de cualquier pieza que cuelgue)
# y se hunden 1.2 cm para que se aplaste el contacto como en una llanta real.
# 2-ene-2027 (Skyline R33): la llanta trae material "Scene_-_Root" (sin "tire") y los RINES se llaman tire33 -> el coche se apoyaba en
# los rines (llantas 9 cm bajo el piso) y la llanta no se cambiaba por la del pack (hueco negro). "mats.llanta" = materiales que SON
# llanta; "mats.no_llanta" = materiales de piezas que NO lo son aunque su nombre diga tire (nombres exactos del dump).
try:
    _MATS0 = next((x.get("mats", {}) for x in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos.json"))) if x["uid"] == A.uid), {})
except Exception:
    _MATS0 = {}
_LL_SI, _LL_NO = set(_MATS0.get("llanta", [])), set(_MATS0.get("no_llanta", []))
def _mats_o(o):
    return {s.material.name for s in o.material_slots if s.material}
def es_ll_ovr(o):
    ms = _mats_o(o); return bool(_LL_SI) and bool(ms) and ms <= _LL_SI
def no_ll_ovr(o):
    ms = _mats_o(o); return bool(_LL_NO) and bool(ms) and ms <= _LL_NO
_ll = [o for o in meshes(objs) if (es_ll_ovr(o) or any(k in (o.name + " " + " ".join(s.material.name for s in o.material_slots if s.material)).lower()
                                      for k in ("tire", "tyre", "rubber", "llanta", "neum", "reifen", "wheel"))) and not no_ll_ovr(o)]
if _LL_SI or _LL_NO:
    print(f"LLANTA_OVR si={sorted(_LL_SI)} no={sorted(_LL_NO)} -> _ll={len(_ll)}", sorted(o.name for o in _ll)[:8])
_zl = min((o.matrix_world @ v.co).z for o in _ll for v in o.data.vertices) if _ll else bbox(objs)[0].z
car.location.z -= _zl + 0.015   # 1.5 cm de aplastado en el contacto
print(f"APOYO llantas={len(_ll)} z_llanta={_zl:.3f} z_min_total={bbox(objs)[0].z:.3f}")
bpy.context.view_layer.update()
MANEJO_SHOT = SHOT["name"].startswith("manejo") or SHOT["name"] == "rueda_gira"


def aplastar_llantas():
    """llanta con peso: la parte que toca se aplana (parche de contacto) y el costado se abomba un poco"""
    n = 0
    for o in _ll:
        nm = txt_(o)
        if not (es_ll_ovr(o) or any(k in nm for k in ("tire", "tyre", "rubber", "llanta", "neum", "reifen"))):
            continue
        if o.data.users > 1:
            o.data = o.data.copy()
        mw = o.matrix_world; inv = mw.inverted()
        ys = [(mw @ Vector(c)).y for c in o.bound_box]
        cy = (max(ys) + min(ys)) / 2; hw = max((max(ys) - min(ys)) / 2, 1e-4)
        for v in o.data.vertices:
            w = mw @ v.co
            if w.z < 0.12:
                if w.z < 0.003:
                    w.z = 0.003                                    # parche plano pegado al piso
                # costado abombado (hasta 1.5 cm) CONTINUO a lo ancho: el centro de la banda no se mueve y los
                # costados salen poco a poco. Antes era +-2.6 cm según el lado del centro -> la banda se partía en dos.
                bulge = ((0.12 - max(w.z, 0.0)) / 0.12) ** 1.5 * 0.015
                t = max(-1.0, min(1.0, (w.y - cy) / hw))
                w.y += bulge * t * abs(t)
                v.co = inv @ w
                n += 1
    print("LLANTAS aplastadas, vertices:", n)


def txt_(o):
    return (o.name + " " + " ".join(s.material.name for s in o.material_slots if s.material)).lower()


def cambiar_llantas():
    """reemplaza las llantas del modelo por una llanta real modelada (banda con relieve, letras en el costado),
    ajustada a cada rueda: mismo centro, eje, radio interior (rin), radio exterior y ancho."""
    global _ll
    ruta = PLAN.get("llanta_archivo")
    if not ruta or not os.path.exists(ruta):
        return
    import numpy as np
    KL = ("tire", "tyre", "llanta", "neum", "reifen", "pneu")
    def es_llanta(o):
        d = o.dimensions * 0
        a_, b_ = bbox([o]); d = b_ - a_
        return (o.material_slots and (es_ll_ovr(o) or all(sl.material and any(k in sl.material.name.lower() for k in KL) for sl in o.material_slots))
                and 0.35 < d.z < 1.0 and abs(d.x - d.z) < 0.25 * d.z and d.y < 0.6 * d.z)
    viejas = [o for o in _ll if es_llanta(o)]
    if not viejas:
        print("LLANTA: el modelo no tiene llantas separadas, no se cambian"); return
    antes = set(bpy.data.objects)
    if ruta.lower().endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=ruta)
    else:
        bpy.ops.import_scene.fbx(filepath=ruta)
    nuevos = [o for o in bpy.data.objects if o not in antes]
    mallas = [o for o in nuevos if o.type == "MESH"]
    bpy.context.view_layer.update()
    cen = lambda o: sum((o.matrix_world @ Vector(c) for c in o.bound_box), Vector()) / 8
    tam = max(max(o.dimensions) for o in mallas)
    grupos = []
    for o in mallas:
        c = cen(o)
        g = next((g_ for g_ in grupos if (g_[0] - c).length < tam * 0.35), None)
        if g: g[1].append(o)
        else: grupos.append([c, [o]])
    P = np.array([list(g[0]) for g in grupos]); eje_g = np.argmax(P.max(0) - P.min(0)) if len(grupos) > 1 else 0
    grupos.sort(key=lambda g: g[0][eje_g])
    elegido = grupos[PLAN.get("llanta_n", -1)][1]
    print("LLANTA grupos", len(grupos), "-> elegido con", len(elegido), "piezas")
    nombres = [o.name for o in nuevos]; quedan = {o.name for o in elegido}
    for nmo in nombres:
        o = bpy.data.objects.get(nmo)
        if o is not None and nmo not in quedan and o.type != "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)
    for o in elegido:   # materiales con nombre de llanta (para el material realista y el polvo)
        for sl in o.material_slots:
            if sl.material and not sl.material.name.startswith("Tire_real"):
                sl.material.name = "Tire_real_" + sl.material.name
    for o in elegido:   # transformaciones aplicadas, sin padres
        mw = o.matrix_world.copy(); o.parent = None; o.data = o.data.copy(); o.data.transform(mw); o.matrix_world = Matrix()
    for nmo in nombres:
        o = bpy.data.objects.get(nmo)
        if o is not None and o.type == "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)

    def marco(cos):
        c = (cos.max(0) + cos.min(0)) / 2
        w, v = np.linalg.eigh(np.cov((cos - c).T))
        a = v[:, 0]; e1 = v[:, 1]; e2 = np.cross(a, e1)
        c = cos.mean(0); d = cos - c; z = d @ a
        c = c + a * (z.max() + z.min()) / 2; d = cos - c; z = d @ a
        rad = d - np.outer(z, a); r = np.linalg.norm(rad, axis=1)
        return c, a, e1, e2, z, r
    def vcos(o):
        n = len(o.data.vertices); arr = np.empty(n * 3); o.data.vertices.foreach_get("co", arr)
        arr = arr.reshape(-1, 3); M = np.array(o.matrix_world)
        return arr @ M[:3, :3].T + M[:3, 3]
    src_cos = np.concatenate([vcos(o) for o in elegido])
    cs, as_, e1s, e2s, zs, rs = marco(src_cos)
    in_s, out_s, w_s = np.percentile(rs, 0.02), np.percentile(rs, 99.9), np.percentile(np.abs(zs), 99.8)   # 0.02: el talón real, no el forro interior
    if PLAN.get("llanta_flip"):
        as_ = -as_; e2s = -e2s
    _a, _b = bbox(objs); ctr_y = (_a.y + _b.y) / 2
    nuevas = []
    for i, t in enumerate(viejas):
        tc_ = vcos(t); ct, at, e1t, e2t, zt, rt = marco(tc_)
        if (ct[1] - ctr_y) * at[1] < 0:   # el costado con letras hacia afuera del coche
            at = -at; e2t = -e2t
        in_t, out_t, w_t = np.percentile(rt, 0.02), np.percentile(rt, 99.8), np.percentile(np.abs(zt), 99.5)
        e1t = e1t - at * (e1t @ at); e1t /= np.linalg.norm(e1t); e2t = np.cross(at, e1t)
        for o in elegido:
            no = o.copy(); no.data = o.data.copy(); link(no); no.name = f"Tire_real_{i}"
            co = vcos(o); d = co - cs; z = d @ as_; rad = d - np.outer(z, as_)
            # cada pieza CONCÉNTRICA al eje: en el pack el disco del costado (letras) viene ~1.3 cm descentrado y, según
            # cómo cae el eje en cada rueda, quedaba abajo y se asomaba bajo la banda como una segunda llanta (AE86 dic-2026)
            p1, p2 = rad @ e1s, rad @ e2s
            rad = rad - np.outer((p1.max() + p1.min()) / 2, e1s) - np.outer((p2.max() + p2.min()) / 2, e2s)
            if i == 0:
                print(f"LLANTA pieza {o.name}: descentrada {1000 * math.hypot((p1.max() + p1.min()) / 2, (p2.max() + p2.min()) / 2):.1f} mm -> centrada")
            r = np.linalg.norm(rad, axis=1) + 1e-9
            u1 = (rad @ e1s) / r; u2 = (rad @ e2s) / r
            r2 = in_t + (r - in_s) * (out_t - in_t) / (out_s - in_s)
            z2 = z * (w_t / w_s)
            new = ct + np.outer(z2, at) + np.outer(r2 * u1, e1t) + np.outer(r2 * u2, e2t)
            no.matrix_world = Matrix(); no.data.vertices.foreach_set("co", new.ravel()); no.data.update()
            for pg in no.data.polygons:
                pg.use_smooth = True
            mw = no.matrix_world.copy(); no.parent = car; no.matrix_parent_inverse = car.matrix_world.inverted(); no.matrix_world = mw
            nuevas.append(no); objs.append(no)
        t.hide_render = True; t.hide_viewport = True
        objs.remove(t)
    for o in elegido:
        bpy.data.objects.remove(o, do_unlink=True)
    _ll = [o for o in _ll if o not in viejas] + nuevas
    bpy.context.view_layer.update()
    print(f"LLANTA real: {len(viejas)} llantas cambiadas (fuente in={in_s:.3f} out={out_s:.3f} w={w_s:.3f})")


cambiar_llantas()

# ------------------------------------------------------------------ MODS de postura (6-dic-2026: el dueño quiere coches MODIFICADOS)
try:
    _MJ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos.json")))
except Exception:
    _MJ = []
MODS = dict(next((x.get("mods", {}) for x in _MJ if x.get("uid") == A.uid), {}))
MODS.update(PLAN.get("mods", {}))
print("MODS", json.dumps(MODS))


def mods_postura():
    """stance: rines más afuera (ancho), camber negativo y suspensión baja hasta casi tocar la salpicadera.
    Se suben las ruedas dentro de los arcos y luego baja todo el coche: las llantas siguen en el piso y la carrocería queda abajo."""
    bajar, camber, ancho = float(MODS.get("bajar", 0)), float(MODS.get("camber", 0)), float(MODS.get("ancho", 0))
    if not (bajar or camber or ancho):
        return
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update()
    a0, b0 = bbox_robusto(objs); L0, W0, H0 = b0 - a0
    KT = ("tire", "tyre", "rubber", "llanta", "neum", "reifen")
    rue = []
    for o in meshes(objs):
        t = txt_(o)
        if any(k in t for k in ("wheel", "tire", "tyre", "rim", "rueda", "llanta", "disc")) and \
                not any(k in t for k in ("caliper", "brake_c", "steer", "volante", "arch", "well", "fender", "cover", "spare")):
            a, b = bbox([o]); d = b - a
            if d.x < L0 * 0.3 and d.y < W0 * 0.45 and 0.2 < d.z < H0 * 0.75:
                rue.append(o)
    grupos = []
    for o in rue:
        c = sum(bbox([o]), Vector()) / 2
        g = next((g_ for g_ in grupos if (g_[0] - c).length < 0.35), None)
        if g: g[1].append(o)
        else: grupos.append([c, [o]])
    for g in grupos:
        g[1] += [o for o in meshes(objs) if o not in rue and o not in g[1] and any(k in txt_(o) for k in ("caliper", "brake", "disc", "rotor", "freno"))
                 and (sum(bbox([o]), Vector()) / 2 - g[0]).length < 0.4]
    mov = [o for g in grupos for o in g[1]]
    if len(grupos) != 4:
        print("MODS postura: no encontré 4 ruedas (", len(grupos), ") -> sin stance"); return

    def mover(obs, M):
        st = set(obs)
        for o in obs:
            q = o.parent
            while q is not None and q not in st:
                q = q.parent
            if q is None:                       # solo los de arriba de la jerarquía (los hijos se mueven con su padre)
                o.matrix_world = M @ o.matrix_world
        bpy.context.view_layer.update()

    for c, obs in grupos:
        lado = 1 if c.y > 0 else -1
        if ancho:
            mover(obs, Matrix.Translation((0, lado * ancho, 0)))
        if camber:
            ll = [o for o in obs if any(k in txt_(o) for k in KT)] or obs
            a, b = bbox(ll)
            piv = Vector(((a.x + b.x) / 2, (a.y + b.y) / 2, a.z))      # gira sobre el contacto: la llanta sigue en el piso
            mover(obs, Matrix.Translation(piv) @ Matrix.Rotation(lado * math.radians(camber), 4, "X") @ Matrix.Translation(-piv))
    hecho = 0.0
    if bajar:
        # hueco real entre la parte de arriba de cada llanta y la carrocería: rayos hacia arriba
        dg = bpy.context.evaluated_depsgraph_get()
        arboles = []
        for o in meshes(objs):
            if o in mov or any(k in txt_(o) for k in ("arch", "well", "liner", "interior", "seat", "engine", "under", "chassis", "exhaust",
                                                       "susp", "shock", "spring", "axle", "strut", "glass", "window")):
                continue
            a, b = bbox([o])
            if not any(a.x - 0.05 < g[0].x < b.x + 0.05 and a.y - 0.4 < g[0].y < b.y + 0.4 and b.z > g[0].z for g in grupos):
                continue
            me = o.evaluated_get(dg).to_mesh(); mw = o.matrix_world
            arboles.append(BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [tuple(pg.vertices) for pg in me.polygons]))
            o.evaluated_get(dg).to_mesh_clear()
        hueco = 9.0
        for c, obs in grupos:
            ll = [o for o in obs if any(k in txt_(o) for k in KT)] or obs
            pts = []
            for o in ll:
                mw = o.matrix_world
                pts += [mw @ v.co for v in o.data.vertices]
            ztop = max(p_.z for p_ in pts)
            arriba = [p_ for p_ in pts if p_.z > ztop - 0.05]
            for p_ in arriba[:: max(1, len(arriba) // 300)]:
                for t_ in arboles:
                    hit = t_.ray_cast(p_ + Vector((0, 0, 0.001)), Vector((0, 0, 1)), 0.3)
                    if hit[0] is not None:
                        hueco = min(hueco, hit[3])
        hecho = max(0.0, min(bajar, hueco - 0.010)) if hueco < 9 else bajar
        if hecho:
            mover(mov, Matrix.Translation((0, 0, hecho)))
            car.location.z -= hecho
            bpy.context.view_layer.update()
        print(f"MODS postura: hueco llanta-salpicadera {hueco * 100:.1f} cm -> bajado {hecho * 100:.1f} cm (pedido {bajar * 100:.0f})")
    print(f"MODS postura: camber {camber} grados, rines {ancho * 100:.1f} cm más afuera")


mods_postura()
if not MANEJO_SHOT:
    aplastar_llantas()
    bpy.context.view_layer.update()
mn, mx = bbox_robusto(objs)
L, W, H = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
print(f"COCHE L={L:.2f} W={W:.2f} H={H:.2f} frente={front} objetos={len(objs)}")

# ---------------- luces del coche, como en uno real:
#  - mica/cover/lente = vidrio transparente (se ve el proyector y el reflector cromado), NUNCA brilla entera
#  - brillan solo los emisores (LED/foco/DRL); direccionales y reversa APAGADAS; marcos y carcasas nunca brillan
#  - si el modelo no trae emisor de calavera, la mica roja brilla poquito (rojo puro, nada de rosa)
K_COVER = ("cover", "lens", "glass", "lampcover", "refraction", "clear", "mica")
K_LUZ = ("light", "lamp", "headl", "tail", "brake_l", "stop", "led", "bulb", "drl", "daylight", "angel", "blinker", "indicator", "faro", "calavera")
K_DRL = ("daylight", "drl", "angel", "led_strip", "ledstrip")
K_APAGADA = ("orange", "amber", "blinker", "indicator", "turn", "signal", "side_reflector", "reverse", "white_cover", "fog")
K_NUNCA = ("frame", "housing", "trim", "chrome", "reflector", "reflec", "carcasa", "window", "windshield")
K_COLA = ("tail", "brake_l", "stop", "rear_l", "calavera")

def _transp(p):
    return p.inputs["Transmission Weight"].default_value > 0.5 or (not p.inputs["Alpha"].is_linked and p.inputs["Alpha"].default_value < 0.6)

def _rojo(p, nm):
    bc = p.inputs["Base Color"].default_value
    return "red" in nm or (not p.inputs["Base Color"].is_linked and bc[0] > 0.15 and bc[0] > 4 * bc[1])

def _es_cola_emisor(m):
    p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
    nm = m.name.lower().replace("detail", "")   # "details" contiene "tail" (Supra GT300: plástico del interior brillaba rojo)
    return bool(p) and any(k in nm for k in K_COLA) and not any(k in nm for k in K_COVER + K_NUNCA + K_APAGADA) and not _transp(p)

LUCES = []   # (socket de emisión, fuerza normal): se animan al encender/apagar
for _m in bpy.data.materials:
    if _m.use_nodes and any(k in _m.name.lower() for k in ("plate", "placa", "licen", "kennz", "matricul", "nummer")):
        _p = next((n for n in _m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if _p:
            for _l in list(_p.inputs["Base Color"].links): _m.node_tree.links.remove(_l)
            _p.inputs["Base Color"].default_value = (0.78, 0.78, 0.74, 1); _p.inputs["Roughness"].default_value = 0.45
            print("PLACA sin texto:", _m.name)
# 10-dic-2026: un mismo material de "luz" usado en faros y calaveras (E30 Pandem: Light_Max1) salía BLANCO atrás.
# Se duplica para los objetos traseros (nombre con tail/rear/heck/calavera) y la copia se llama "<mat>_tail" -> brilla rojo.
for _o in meshes(objs):
    _on = _o.name.lower()
    if not any(k in _on for k in ("tail", "rear_l", "rearl", "heck", "calavera", "backlight", "back_light")):
        continue
    for _sl in _o.material_slots:
        _mm = _sl.material
        if not _mm or "tail" in _mm.name.lower() or not any(k in _mm.name.lower() for k in ("light", "lamp", "led", "bulb", "emis")):
            continue
        if any(k in _mm.name.lower() for k in K_COVER + K_APAGADA + ("red", "orange", "amber")):
            continue
        _cp = bpy.data.materials.get(_mm.name + "_tail") or _mm.copy()
        _cp.name = _mm.name + "_tail"; _sl.material = _cp
        print("LUZ trasera separada:", _mm.name, "->", _cp.name, "en", _o.name)
HAY_EMISOR_COLA = any(_es_cola_emisor(m) for m in bpy.data.materials)

def luz_mat(m, p, nm):
    es, ec = p.inputs["Emission Strength"], p.inputs["Emission Color"]
    if any(k in nm for k in ("rim", "wheel", "brake_disc", "caliper", "disc", "rin_", "rueda", "freno")) and "light" not in nm:
        es.default_value = 0.0; return
    if not any(k in nm for k in K_LUZ + ("lens", "lampcover", "refraction", "cover", "mica")):
        return   # ventanas y demás vidrios no se tocan
    cover = any(k in nm for k in K_COVER) or _transp(p)
    drl = any(k in nm for k in K_DRL)
    def sin_tex():
        for l in list(ec.links): m.node_tree.links.remove(l)
    # 1) cuánto brilla
    if drl:   # tira DRL: difusor que brilla blanco frío
        sin_tex(); ec.default_value = (0.92, 0.96, 1.0, 1); es.default_value = 5.0
        if not p.inputs["Alpha"].is_linked: p.inputs["Alpha"].default_value = 1.0
    elif any(k in nm for k in K_APAGADA + K_NUNCA):
        es.default_value = 0.0
    elif cover:
        es.default_value = 0.0
        if _rojo(p, nm) and not HAY_EMISOR_COLA:   # sin LEDs de calavera en el modelo: la mica roja brilla poquito
            sin_tex(); ec.default_value = (1.0, 0.0, 0.0, 1); es.default_value = 1.3   # más fuerte se va a rosa con AgX
    elif any(k in nm for k in K_COLA):   # LEDs de calavera
        if not ec.is_linked: ec.default_value = (1.0, 0.004, 0.002, 1)
        es.default_value = 4.0
    elif nm.endswith("lights") and p.inputs["Base Color"].is_linked:
        es.default_value = 0.0   # atlas con todas las luces en una textura: no se puede separar faro/calavera -> apagado
    else:   # emisor de faro (LED/proyector)
        if not ec.is_linked: ec.default_value = (0.95, 0.97, 1.0, 1)
        es.default_value = 4.0
    # 2) las micas son vidrio físico: reflejan y dejan ver el interior (no fantasma semitransparente)
    if cover and not drl and not p.inputs["Alpha"].is_linked:
        bc = p.inputs["Base Color"]
        if not bc.is_linked and sum(bc.default_value[:3]) < 0.3 and p.inputs["Metallic"].default_value > 0.5 \
                and not any(k in nm for k in ("black", "balck", "tint", "smoke", "spoiler")):
            bc.default_value = (1, 1, 1, 1)   # mica "negra" de exportación = en realidad transparente
        p.inputs["Alpha"].default_value = 1.0
        p.inputs["Transmission Weight"].default_value = 1.0
        p.inputs["Roughness"].default_value = min(p.inputs["Roughness"].default_value, 0.05)
        p.inputs["Metallic"].default_value = 0.0
        p.inputs["IOR"].default_value = 1.5
    if es.default_value > 0:
        LUCES.append((es, es.default_value))
    if es.default_value == 0 and any(k in nm for k in ("tail", "calavera", "rear_light", "rearlight", "stop")) and p.inputs["Base Color"].is_linked:
        # la mica roja viene pintada en la textura (AE86): emite solo donde la textura es roja -> calavera encendida completa
        nt_ = m.node_tree; src = p.inputs["Base Color"].links[0].from_socket
        sep = nt_.nodes.new("ShaderNodeSeparateColor"); nt_.links.new(src, sep.inputs[0])
        gb = nt_.nodes.new("ShaderNodeMath"); gb.operation = "MAXIMUM"
        nt_.links.new(sep.outputs[1], gb.inputs[0]); nt_.links.new(sep.outputs[2], gb.inputs[1])
        rojo = nt_.nodes.new("ShaderNodeMath"); rojo.operation = "SUBTRACT"
        nt_.links.new(sep.outputs[0], rojo.inputs[0]); nt_.links.new(gb.outputs[0], rojo.inputs[1])
        mr = nt_.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.12; mr.inputs["From Max"].default_value = 0.35
        mr.inputs["To Max"].default_value = 3.5; nt_.links.new(rojo.outputs[0], mr.inputs["Value"])
        for l in list(ec.links): nt_.links.remove(l)
        ec.default_value = (1.0, 0.02, 0.01, 1); nt_.links.new(mr.outputs["Result"], es)
        LUCES.append((mr.inputs["To Max"], 3.5))
        print(f"LUZFIX {m.name}: calavera por textura (solo rojo)")
    print(f"LUZFIX {m.name}: emis={es.default_value} cover={cover} drl={drl}")

# Pintura con laca (clearcoat) y luces del coche encendidas
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not p:
        continue
    nm = m.name.lower()
    if any(k in nm for k in ("paint", "body", "carpaint", "car_paint", "pintura", "exterior")):
        p.inputs["Coat Weight"].default_value = 1.0
        p.inputs["Coat Roughness"].default_value = 0.03
        for l in list(p.inputs["Emission Color"].links):   # pintura nunca emite luz
            m.node_tree.links.remove(l)
        p.inputs["Emission Strength"].default_value = 0.0
        continue
    luz_mat(m, p, nm.replace("detail", ""))

# ------------------------------------------------------------------ decoración (livery)
# Colores de fábrica reales + rines/calipers + franjas; nada de texto ni logos inventados.
LIVERIES = {
    "gt3_blanco":   dict(pintura=(0.80, 0.81, 0.82), metal=0.0, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.6, 0.01, 0.01), franjas="lateral", franja=(0.01, 0.01, 0.01), techo=True),
    "guards_red":   dict(pintura=(0.50, 0.012, 0.008), metal=0.0, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.75, 0.55, 0.02), franjas="ninguna", techo=False),
    "miami_blue":   dict(pintura=(0.015, 0.22, 0.50), metal=0.25, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.6, 0.01, 0.01), franjas="ninguna", techo=True),
    "gulf":         dict(pintura=(0.30, 0.58, 0.78), metal=0.0, rin=(0.55, 0.56, 0.58), rin_metal=1.0, caliper=(0.6, 0.01, 0.01), franjas="racing", franja=(0.85, 0.22, 0.01), techo=False),
    "negro_oro":    dict(pintura=(0.008, 0.008, 0.009), metal=0.5, rin=(0.62, 0.42, 0.11), rin_metal=1.0, caliper=(0.62, 0.42, 0.11), franjas="ninguna", techo=False),
    "verde_python": dict(pintura=(0.10, 0.42, 0.04), metal=0.15, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.75, 0.55, 0.02), franjas="lateral", franja=(0.01, 0.01, 0.01), techo=True),
    "amarillo":     dict(pintura=(0.85, 0.42, 0.0), metal=0.0, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.01, 0.01, 0.01), franjas="racing", franja=(0.01, 0.01, 0.01), techo=False),
    "rojo_blanco":  dict(pintura=(0.45, 0.01, 0.01), metal=0.2, rin=(0.55, 0.56, 0.58), rin_metal=1.0, caliper=(0.01, 0.01, 0.01), franjas="racing", franja=(0.82, 0.82, 0.82), techo=False),
    "morado":       dict(pintura=(0.12, 0.02, 0.30), metal=0.45, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.75, 0.55, 0.02), franjas="ninguna", techo=True),
    "panda":        dict(pintura=(0.80, 0.81, 0.82), metal=0.0, rin=(0.42, 0.26, 0.07), rin_metal=1.0, caliper=(0.6, 0.01, 0.01), franjas="bajo", franja=(0.008, 0.008, 0.008), techo=False),
    "negro_mate":   dict(pintura=(0.006, 0.006, 0.007), metal=0.0, mate=True, rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.6, 0.01, 0.01), franjas="ninguna", techo=False),
    "morado_oro":   dict(pintura=(0.10, 0.015, 0.28), metal=0.5, rin=(0.62, 0.42, 0.11), rin_metal=1.0, caliper=(0.62, 0.42, 0.11), franjas="ninguna", techo=False),
    "oro":          dict(pintura=(0.50, 0.33, 0.08), metal=0.8, rin=(0.62, 0.42, 0.11), rin_metal=1.0, caliper=(0.01, 0.01, 0.01), franjas="ninguna", techo=False),
    "naranja_bronce": dict(pintura=(0.85, 0.22, 0.0), metal=0.1, rin=(0.42, 0.26, 0.07), rin_metal=1.0, caliper=(0.01, 0.01, 0.01), franjas="ninguna", techo=False),
    "blanco_bronce": dict(pintura=(0.80, 0.81, 0.82), metal=0.0, rin=(0.42, 0.26, 0.07), rin_metal=1.0, caliper=(0.6, 0.01, 0.01), franjas="ninguna", techo=False),
    "naranja":      dict(pintura=(0.90, 0.13, 0.0), metal=0.1, rin=(0.08, 0.08, 0.09), rin_metal=1.0, caliper=(0.01, 0.01, 0.01), franjas="lateral", franja=(0.01, 0.01, 0.01), techo=True),
    # wraps de coche modificado (6-dic-2026): camaleón (película delgada: cambia de morado a verde/azul según el ángulo), mate, satinado
    "camaleon":     dict(pintura=(0.025, 0.012, 0.06), metal=0.85, pelicula=(560.0, 1.65), rin=(0.42, 0.26, 0.07), rin_metal=1.0, caliper=(0.75, 0.55, 0.02), franjas="diagonal", franja=(0.008, 0.008, 0.008), techo="carbono"),
    "nardo_mate":   dict(pintura=(0.20, 0.21, 0.22), metal=0.0, acabado="mate", rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.75, 0.55, 0.02), franjas="diagonal", franja=(0.45, 0.75, 0.02), techo="carbono"),
    "satin_morado": dict(pintura=(0.11, 0.015, 0.30), metal=0.6, acabado="satin", rin=(0.62, 0.42, 0.11), rin_metal=1.0, caliper=(0.6, 0.01, 0.01), franjas="diagonal", franja=(0.008, 0.008, 0.008), techo="carbono"),
    "cromo_negro":  dict(pintura=(0.06, 0.06, 0.07), metal=1.0, acabado="cromo", rin=(0.015, 0.015, 0.015), rin_metal=0.3, caliper=(0.6, 0.01, 0.01), franjas="ninguna", techo="carbono"),
}
try:
    MODELOS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos.json")))
except Exception:
    MODELOS = []
LIV = SHOT.get("livery", PLAN.get("livery")) or ""
if LIV == "serie":   # formato transformación: antes del drop el coche de fábrica
    LIV = ""
OVR = {}
try:
    OVR = next((x.get("mats", {}) for x in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos.json"))) if x["uid"] == A.uid), {})
except Exception as e:
    print("sin overrides", e)
# 2-ene-2027 (Cefiro A31): la calca "VOLK RACING" del rayo (Material_25) sale en ESPEJO en la toma rueda -> "mats.ocultar" = materiales
# cuyas piezas se esconden (solo objetos con TODOS sus materiales en la lista; nombres exactos del dump).
_OC = set(OVR.get("ocultar", []))
if _OC:
    _oc_n = 0
    for _oc_o in list(meshes(objs)):
        _oc_m = {s_.material.name for s_ in _oc_o.material_slots if s_.material}
        if _oc_m and _oc_m <= _OC:
            _oc_o.hide_render = True; _oc_o.hide_viewport = True; objs.remove(_oc_o); _oc_n += 1
    print("OCULTAR", sorted(_OC), "piezas:", _oc_n)

# 14-dic-2026: luces configuradas a mano en modelos.json -> "mats": {"faro": [...], "drl": [...], "calavera": [...],
# "mica": [...], "mica_roja": [...], "mica_roja_on": [...], "calavera_tex"/"faro_tex"/"faro_calavera_tex": [...], "apagar": [...]} (nombres de material tal cual del dump; ".001" etc. también cuentan).
# Se aplica DESPUÉS de luz_mat y manda sobre lo automático. Color fijo (sin textura): una textura de atlas como emisión se ve
# como disco plano.
def _luz_ovr():
    grupos = {k: set(OVR.get(k, [])) for k in ("faro", "drl", "calavera", "faro_calavera", "calavera_tex", "faro_tex", "faro_calavera_tex", "mica", "mica_roja", "mica_roja_on", "apagar")}
    if not any(grupos.values()):
        return
    fz = OVR.get("fuerza", {})
    for m in bpy.data.materials:
        p = bsdf_(m)
        if not p:
            continue
        base = m.name.split(".")[0]
        g = next((k for k, v in grupos.items() if m.name in v or base in v), None)
        if not g:
            continue
        nt_ = m.node_tree; es, ec = p.inputs["Emission Strength"], p.inputs["Emission Color"]
        LUCES[:] = [(s, b) for (s, b) in LUCES if s.id_data != nt_]   # lo automático de este material ya no cuenta
        for l in list(es.links) + list(ec.links):
            nt_.links.remove(l)
        es.default_value = 0.0
        if g in ("calavera_tex", "faro_tex", "faro_calavera_tex"):
            # 24-dic-2026: luces en un atlas/textura: brilla la PROPIA textura (se ven los aros/LEDs/reflectores) teñida de rojo
            # atrás y blanco frío adelante, en vez de un panel plano de un solo color
            Lk = nt_.links.new; bc = p.inputs["Base Color"]
            tinte = nt_.nodes.new("ShaderNodeMix"); tinte.data_type = "RGBA"
            tinte.inputs[6].default_value = (1.0, 0.004, 0.002, 1); tinte.inputs[7].default_value = (0.95, 0.97, 1.0, 1)
            if g == "faro_calavera_tex":
                geo = nt_.nodes.new("ShaderNodeNewGeometry"); sx = nt_.nodes.new("ShaderNodeSeparateXYZ"); Lk(geo.outputs["Position"], sx.inputs[0])
                fr = nt_.nodes.new("ShaderNodeMath"); fr.operation = "GREATER_THAN"; fr.inputs[1].default_value = 0.0
                Lk(sx.outputs["X"], fr.inputs[0]); Lk(fr.outputs[0], tinte.inputs[0])
            else:
                tinte.inputs[0].default_value = 1.0 if g == "faro_tex" else 0.0
            bw = nt_.nodes.new("ShaderNodeSeparateColor")
            if bc.is_linked: Lk(bc.links[0].from_socket, bw.inputs[0])
            else: bw.inputs[0].default_value = bc.default_value
            mxc = nt_.nodes.new("ShaderNodeMath"); mxc.operation = "MAXIMUM"; Lk(bw.outputs[0], mxc.inputs[0]); Lk(bw.outputs[1], mxc.inputs[1])
            pw = nt_.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 1.5; Lk(mxc.outputs[0], pw.inputs[0])   # más contraste
            mul = nt_.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = float(fz.get(g, 2.0))
            Lk(pw.outputs[0], mul.inputs[0]); Lk(mul.outputs[0], es); Lk(tinte.outputs[2], ec)
            LUCES.append((mul.inputs[1], mul.inputs[1].default_value))
        elif g in ("faro", "drl", "calavera"):
            ec.default_value = {"faro": (0.95, 0.97, 1.0, 1), "drl": (0.92, 0.96, 1.0, 1), "calavera": (1.0, 0.004, 0.002, 1)}[g]
            es.default_value = float(fz.get(g, {"faro": 4.0, "drl": 5.0, "calavera": 4.0}[g]))
            if g == "calavera" and OVR.get("prisma"):
                # 25-dic-2026: disco rojo liso (RX-7) = se ve plano. Lente prismático: celdas de ~7 mm con centro brillante y orillas oscuras
                Lk = nt_.links.new
                geo = nt_.nodes.new("ShaderNodeNewGeometry"); vo = nt_.nodes.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 140.0
                vo.inputs["Randomness"].default_value = 0.0; Lk(geo.outputs["Position"], vo.inputs["Vector"])
                mr_ = nt_.nodes.new("ShaderNodeMapRange"); mr_.inputs["From Min"].default_value = 0.1; mr_.inputs["From Max"].default_value = 0.65
                mr_.inputs["To Min"].default_value = 1.0; mr_.inputs["To Max"].default_value = 0.12; Lk(vo.outputs["Distance"], mr_.inputs["Value"])
                mul = nt_.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = es.default_value
                Lk(mr_.outputs["Result"], mul.inputs[0]); Lk(mul.outputs[0], es)
                p.inputs["Base Color"].default_value = (0.25, 0.002, 0.001, 1)
                LUCES.append((mul.inputs[1], mul.inputs[1].default_value))
            else:
                LUCES.append((es, es.default_value))
        elif g == "faro_calavera":   # mismo material adelante y atrás: blanco frío en x>0 (frente), rojo atrás
            Lk = nt_.links.new
            geo = nt_.nodes.new("ShaderNodeNewGeometry"); sx = nt_.nodes.new("ShaderNodeSeparateXYZ"); Lk(geo.outputs["Position"], sx.inputs[0])
            fr = nt_.nodes.new("ShaderNodeMath"); fr.operation = "GREATER_THAN"; fr.inputs[1].default_value = 0.0; Lk(sx.outputs["X"], fr.inputs[0])
            col = nt_.nodes.new("ShaderNodeMix"); col.data_type = "RGBA"
            col.inputs[6].default_value = (1.0, 0.004, 0.002, 1); col.inputs[7].default_value = (0.95, 0.97, 1.0, 1)
            Lk(fr.outputs[0], col.inputs[0]); Lk(col.outputs[2], ec)
            mul = nt_.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[0].default_value = 1.0
            mul.inputs[1].default_value = float(fz.get("faro_calavera", 4.0)); Lk(mul.outputs[0], es)
            LUCES.append((mul.inputs[1], mul.inputs[1].default_value))
        elif g in ("mica", "mica_roja", "mica_roja_on"):
            for k in ("Base Color", "Alpha", "Transmission Weight"):
                for l in list(p.inputs[k].links):
                    nt_.links.remove(l)
            # mica roja oscura: un rojo claro con mucha luz se va a salmón/rosa con AgX (E30 Pandem 14-dic)
            p.inputs["Base Color"].default_value = (1, 1, 1, 1) if g == "mica" else (*OVR.get("color_mica_roja", (0.45, 0.004, 0.002)), 1)
            p.inputs["Alpha"].default_value = 1.0; p.inputs["Transmission Weight"].default_value = 1.0
            p.inputs["Roughness"].default_value = 0.03; p.inputs["Metallic"].default_value = 0.0; p.inputs["IOR"].default_value = 1.5
            if g == "mica_roja_on":   # calavera sin LEDs modelados: vidrio rojo que además brilla (se sigue viendo el reflector de adentro)
                ec.default_value = (1.0, 0.0, 0.0, 1); es.default_value = float(fz.get(g, 0.6)); LUCES.append((es, es.default_value))
        print(f"LUZOVR {m.name}: {g} emis={es.default_value}")

def bsdf_(m):
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
_luz_ovr()

area = {}
for o in meshes(objs):
    sx, sy, sz = o.matrix_world.to_scale()
    f = abs(sx * sy)
    for pg in o.data.polygons:
        if pg.material_index < len(o.material_slots) and o.material_slots[pg.material_index].material:
            mt = o.material_slots[pg.material_index].material
            area[mt.name] = area.get(mt.name, 0) + pg.area * f
for nm_, a_ in sorted(area.items(), key=lambda x: -x[1])[:25]:
    _m = bpy.data.materials.get(nm_); _p = next((n for n in _m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if _m and _m.use_nodes else None
    _e = f"emis={_p.inputs['Emission Strength'].default_value:.1f}{'(tex)' if _p.inputs['Emission Color'].is_linked else ''} rough={_p.inputs['Roughness'].default_value:.2f}{'(tex)' if _p.inputs['Roughness'].is_linked else ''} normal={'si' if _p.inputs['Normal'].is_linked else 'no'}" if _p else "sin principled"
    print(f"MAT {a_:7.3f} m2  {nm_}  {_e}")

import re
def tiene(nm, ks):   # "rim" solo como palabra/prefijo (no "trim" ni "primary")
    return any(re.search(r"(^|[^a-z])rim", nm) if k == "rim" else (k in nm) for k in ks)
NO_PINTURA = ("glass", "window", "vidrio", "cristal", "tire", "tyre", "rubber", "llanta", "interior", "seat", "chrome", "light", "lamp", "plate",
              "placa", "rim", "wheel", "brake", "caliper", "disc", "grill", "grille", "mesh", "carbon", "black", "trim", "badge", "logo", "emblem",
              "exhaust", "mirror_glass", "dash", "leather", "fabric", "under", "chassis", "engine", "shadow", "decal", "lens")
pintura = set(OVR.get("pintura", [])) or {m for m in area if tiene(m.lower(), ("paint", "carpaint", "car_paint", "pintura", "body", "exterior")) and not tiene(m.lower(), NO_PINTURA)}
if not pintura and area:   # sin nombres útiles: el material más grande que no sea vidrio/llanta/etc.
    cand = [m for m in sorted(area, key=lambda x: -area[x]) if not tiene(m.lower(), NO_PINTURA)]
    pintura = set(cand[:1])
rines = set(OVR.get("rin", [])) or {m for m in area if tiene(m.lower(), ("rim", "wheel", "rin_", "felge")) and not tiene(m.lower(), ("tire", "tyre", "rubber", "llanta", "brake", "caliper", "disc", "steer", "volante", "bolt", "nut"))}
if not OVR.get("rin"):
    _NO_RIN = ("tire", "tyre", "rubber", "llanta", "brake", "caliper", "disc", "steer", "volante", "bolt", "nut", "glass", "light", "paint", "interior")
    for o in meshes(objs):
        if tiene(o.name.lower(), ("rim", "wheel", "felge")) and not any(k in o.name.lower() for k in ("steer", "volante", "spare", "arch")):
            for sl in o.material_slots:
                if sl.material and not tiene(sl.material.name.lower(), _NO_RIN):
                    rines.add(sl.material.name)
calipers = set(OVR.get("caliper", [])) or {m for m in area if tiene(m.lower(), ("caliper", "brake_c", "pinza", "bremssattel"))}
print("PINTURA", sorted(pintura), "RINES", sorted(rines), "CALIPERS", sorted(calipers), "LIVERY", LIV)

F, B = mx.x, mn.x
ref = empty("RefMundo")   # coordenadas de mundo para las franjas (el coche ya está normalizado)

def bsdf(m):
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None

def color_fijo(p, col, metal, rough):
    nt = p.id_data
    for k in ("Base Color", "Metallic", "Roughness"):
        for l in list(p.inputs[k].links):
            nt.links.remove(l)
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    # sin brillo propio: algunos modelos traen emisión horneada en la pintura y se ve plana como plástico
    for l in list(p.inputs["Emission Color"].links):
        nt.links.remove(l)
    p.inputs["Emission Strength"].default_value = 0.0

def carbono_color(nt):
    """tejido de fibra de carbono 2x2 (cuadros finos a 45°), color casi negro con matiz azul"""
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.object = ref
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(45))
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    ck = nt.nodes.new("ShaderNodeTexChecker"); ck.inputs["Scale"].default_value = 160.0
    ck.inputs["Color1"].default_value = (0.010, 0.010, 0.012, 1); ck.inputs["Color2"].default_value = (0.045, 0.046, 0.052, 1)
    nt.links.new(mp.outputs["Vector"], ck.inputs["Vector"])
    return ck.outputs["Color"]


def mascara_pintura(nt, cfg):
    """devuelve un socket 0..1: 1 = franja/techo (color secundario), 0 = pintura"""
    N_ = nt.nodes; Lk = nt.links.new
    tc = N_.new("ShaderNodeTexCoord"); tc.object = ref
    xyz = N_.new("ShaderNodeSeparateXYZ"); Lk(tc.outputs["Object"], xyz.inputs[0])
    geo = N_.new("ShaderNodeNewGeometry"); nrm = N_.new("ShaderNodeSeparateXYZ"); Lk(geo.outputs["Normal"], nrm.inputs[0])
    def op(o, a, b=None, clamp=True):
        n = N_.new("ShaderNodeMath"); n.operation = o; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: Lk(v, n.inputs[i])
        return n.outputs[0]
    def banda(v, lo, hi, s=0.006):   # 1 entre lo y hi con borde suave
        return op("MULTIPLY", op("GREATER_THAN", v, lo), op("LESS_THAN", v, hi))
    franja = techo = None
    ay = op("ABSOLUTE", xyz.outputs["Y"], None, False)
    any_ = op("ABSOLUTE", nrm.outputs["Y"], None, False)
    if cfg.get("franjas") == "racing":   # dos franjas por el centro, cofre-techo-cajuela
        # vinil que envuelve todo lo que cae dentro de la banda (sin cortes por inclinación = sin pedazos grises), menos los bajos
        franja = op("MULTIPLY", banda(ay, 0.06, 0.24), op("GREATER_THAN", nrm.outputs["Z"], -0.6))
    elif cfg.get("franjas") == "lateral":   # franja baja a lo largo del costado
        z = xyz.outputs["Z"]; x = xyz.outputs["X"]
        franja = op("MULTIPLY", op("MULTIPLY", banda(z, 0.27, 0.36), op("GREATER_THAN", any_, 0.45)), banda(x, B + 0.95, F - 1.05))
    elif cfg.get("franjas") == "diagonal":   # vinil de carreras: dos cortes diagonales en cada costado (sin texto ni logos)
        z = xyz.outputs["Z"]; x = xyz.outputs["X"]
        un = N_.new("ShaderNodeMath"); un.operation = "MULTIPLY_ADD"; un.inputs[1].default_value = 0.9
        Lk(z, un.inputs[0]); Lk(x, un.inputs[2]); u = un.outputs[0]
        c0 = (B + F) / 2 - 0.35
        lados = op("MULTIPLY", op("GREATER_THAN", any_, 0.45), banda(z, 0.22, H - 0.38))
        franja = op("MULTIPLY", lados, op("MAXIMUM", banda(u, c0, c0 + 0.17), banda(u, c0 + 0.25, c0 + 0.31)))
    elif cfg.get("franjas") == "bajo":   # dos tonos: parte baja de otro color (estilo panda)
        franja = op("LESS_THAN", xyz.outputs["Z"], H * 0.36)
    if cfg.get("techo"):   # techo negro brillante
        techo = op("MULTIPLY", op("GREATER_THAN", xyz.outputs["Z"], H - 0.2), op("GREATER_THAN", nrm.outputs["Z"], 0.25))
    return franja, techo

MASCARA_FRANJA = {}
if LIV in LIVERIES:
    cfg = LIVERIES[LIV]
    for m in bpy.data.materials:
        p = bsdf(m)
        if not p:
            continue
        if m.name in pintura:
            color_fijo(p, cfg["pintura"], cfg["metal"], 0.28 if cfg["metal"] else 0.2)
            p.inputs["Coat Weight"].default_value = 0.0 if cfg.get("mate") else 1.0; p.inputs["Coat Roughness"].default_value = 0.03
            if cfg.get("mate"):
                p.inputs["Roughness"].default_value = 0.38
            nt = m.node_tree
            franja, techo = mascara_pintura(nt, cfg)
            sock = None; mk_total = None
            if cfg.get("pelicula"):   # camaleón: película delgada sobre base metálica oscura
                try:
                    p.inputs["Thin Film Thickness"].default_value, p.inputs["Thin Film IOR"].default_value = cfg["pelicula"]
                except KeyError:
                    print("AVISO: esta versión de Blender no tiene Thin Film (camaleón sin cambio de color)")
            m["acabado"] = cfg.get("acabado", "mate" if cfg.get("mate") else "laca")
            if m["acabado"] == "satin":
                p.inputs["Roughness"].default_value = 0.32
            elif m["acabado"] == "cromo":
                p.inputs["Roughness"].default_value = 0.04
            for mk, col in ((franja, cfg.get("franja", (0.01, 0.01, 0.01))), (techo, (0.008, 0.008, 0.008))):
                if mk is None:
                    continue
                mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
                nt.links.new(mk, mix.inputs["Factor"])
                if sock is None: mix.inputs[6].default_value = (*cfg["pintura"], 1)
                else: nt.links.new(sock, mix.inputs[6])
                mix.inputs[7].default_value = (*col, 1)
                if mk is techo and cfg.get("techo") == "carbono":
                    nt.links.new(carbono_color(nt), mix.inputs[7])
                    # el carbono NO lleva la película camaleón ni metal (salía un techo verde tornasol): se apagan con la máscara
                    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
                    nt.links.new(mk, inv.inputs[1])
                    for nombre_in, val in (("Thin Film Thickness", (cfg.get("pelicula") or (0.0, 0))[0]), ("Metallic", cfg.get("metal", 0.0))):
                        if nombre_in in p.inputs and not p.inputs[nombre_in].is_linked:
                            mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = val
                            nt.links.new(inv.outputs[0], mu.inputs[0]); nt.links.new(mu.outputs[0], p.inputs[nombre_in])
                sock = mix.outputs[2]
                if mk_total is None: mk_total = mk
                else:
                    mxn = nt.nodes.new("ShaderNodeMath"); mxn.operation = "MAXIMUM"
                    nt.links.new(mk_total, mxn.inputs[0]); nt.links.new(mk, mxn.inputs[1]); mk_total = mxn.outputs[0]
            if sock is not None:
                MASCARA_FRANJA[m.name] = mk_total
                nt.links.new(sock, p.inputs["Base Color"])
                if cfg["metal"]:   # franjas y techo sin metalizado
                    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
                    nt.links.new(mk_total, inv.inputs[1])
                    mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = cfg["metal"]
                    nt.links.new(inv.outputs[0], mm.inputs[0]); nt.links.new(mm.outputs[0], p.inputs["Metallic"])
        elif m.name in rines:
            oscuro = sum(cfg["rin"]) < 0.1
            color_fijo(p, (0.11, 0.11, 0.12) if oscuro else cfg["rin"], 1.0 if oscuro else max(cfg["rin_metal"], 0.6), 0.12)
            p.inputs["Coat Weight"].default_value = 1.0; p.inputs["Coat Roughness"].default_value = 0.03
        elif m.name in calipers:
            color_fijo(p, cfg["caliper"], 0.0, 0.35)

# ------------------------------------------------------------------ realismo de materiales
def _n(nt, tipo, **kw):
    n = nt.nodes.new(tipo)
    for k, v in kw.items():
        if k.startswith("i_"):
            n.inputs[k[2:].replace("_", " ")].default_value = v
        else:
            setattr(n, k, v)
    return n


def material_llanta(m):
    """llanta real: banda mate (0.85) y costado con brillo leve (0.5); polvo café-gris en ranuras (AO/pointiness) y abajo"""
    p = bsdf(m)
    if not p or m.get("llanta_ok"):
        return
    m["llanta_ok"] = True
    nt = m.node_tree; L_ = nt.links.new
    geo = _n(nt, "ShaderNodeNewGeometry"); sn = _n(nt, "ShaderNodeSeparateXYZ"); L_(geo.outputs["Normal"], sn.inputs[0])
    ay = _n(nt, "ShaderNodeMath", operation="ABSOLUTE"); L_(sn.outputs["Y"], ay.inputs[0])
    cost = _n(nt, "ShaderNodeMapRange", i_From_Min=0.55, i_From_Max=0.85, i_To_Min=0.0, i_To_Max=1.0); L_(ay.outputs[0], cost.inputs["Value"])
    rg = _n(nt, "ShaderNodeMapRange", i_From_Min=0.0, i_From_Max=1.0, i_To_Min=0.8, i_To_Max=0.5); L_(cost.outputs["Result"], rg.inputs["Value"])
    # polvo: cavidades (AO + pointiness) y parte baja, cortado con ruido; color café-gris
    ao = _n(nt, "ShaderNodeAmbientOcclusion", samples=8, i_Distance=0.025)
    inv = _n(nt, "ShaderNodeMath", operation="SUBTRACT"); inv.inputs[0].default_value = 1.0; L_(ao.outputs["AO"], inv.inputs[1])
    pt = _n(nt, "ShaderNodeMapRange", i_From_Min=0.5, i_From_Max=0.42, i_To_Min=0.0, i_To_Max=1.0); L_(geo.outputs["Pointiness"], pt.inputs["Value"])
    cav = _n(nt, "ShaderNodeMath", operation="MAXIMUM"); L_(inv.outputs[0], cav.inputs[0]); L_(pt.outputs["Result"], cav.inputs[1])
    tc = _n(nt, "ShaderNodeTexCoord", object=ref); sz = _n(nt, "ShaderNodeSeparateXYZ"); L_(tc.outputs["Object"], sz.inputs[0])
    abajo = _n(nt, "ShaderNodeMapRange", i_From_Min=0.45, i_From_Max=0.05, i_To_Min=0.15, i_To_Max=0.6); L_(sz.outputs["Z"], abajo.inputs["Value"])
    suma = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); suma.inputs[1].default_value = 0.8
    L_(cav.outputs[0], suma.inputs[0]); L_(abajo.outputs["Result"], suma.inputs[2])
    nz = _n(nt, "ShaderNodeTexNoise", i_Scale=35.0, i_Detail=4.0); L_(tc.outputs["Object"], nz.inputs["Vector"])
    nzm = _n(nt, "ShaderNodeMapRange", i_From_Min=0.35, i_From_Max=0.65, i_To_Min=0.55, i_To_Max=1.0); L_(nz.outputs["Fac"], nzm.inputs["Value"])
    pol0 = _n(nt, "ShaderNodeMath", operation="MULTIPLY", use_clamp=True); L_(suma.outputs[0], pol0.inputs[0]); L_(nzm.outputs["Result"], pol0.inputs[1])
    # 24-dic-2026: con el polvo al 100% las llantas salían beige tipo yeso (Hoonicorn, R34, Lexus, RX-7). Hule negro con polvo leve.
    pol = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); pol.inputs[1].default_value = PLAN.get("polvo_llanta", 0.22); L_(pol0.outputs[0], pol.inputs[0])
    mix = _n(nt, "ShaderNodeMix", data_type="RGBA"); L_(pol.outputs[0], mix.inputs["Factor"])
    bc = p.inputs["Base Color"]
    if bc.is_linked:
        L_(bc.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = (0.025, 0.025, 0.027, 1)
    mix.inputs[7].default_value = (*PLAN.get("polvo", (0.30, 0.25, 0.19)), 1)   # polvo del lugar (café-gris)
    L_(mix.outputs[2], bc)
    if not p.inputs["Normal"].is_linked and mix.inputs[6].is_linked:
        # letras del costado en relieve: la textura de color (letras claras sobre hule oscuro) se usa como altura
        tex_out = mix.inputs[6].links[0].from_socket
        bw = _n(nt, "ShaderNodeRGBToBW"); L_(tex_out, bw.inputs["Color"])
        bump = _n(nt, "ShaderNodeBump", i_Strength=0.6, i_Distance=0.002); L_(bw.outputs["Val"], bump.inputs["Height"])
        L_(bump.outputs["Normal"], p.inputs["Normal"])
    print("LLANTA", m.name, "relieve/normal:", p.inputs["Normal"].is_linked)
    rpol = _n(nt, "ShaderNodeMath", operation="MAXIMUM"); L_(rg.outputs["Result"], rpol.inputs[0])
    rp2 = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); rp2.inputs[1].default_value = 0.95; L_(pol.outputs[0], rp2.inputs[0])
    L_(rp2.outputs[0], rpol.inputs[1])
    for l in list(p.inputs["Roughness"].links):
        nt.links.remove(l)
    L_(rpol.outputs[0], p.inputs["Roughness"])
    p.inputs["Specular IOR Level"].default_value = 0.35; p.inputs["Metallic"].default_value = 0.0


def pintura_real(m, p):
    """laca MUY brillante (coat 0.03) con orange peel; swirls finos en el relieve; polvo en la parte baja"""
    nt = m.node_tree; L_ = nt.links.new
    tc = _n(nt, "ShaderNodeTexCoord", object=ref)   # metros reales (el objeto importado puede estar en cm)
    peel = _n(nt, "ShaderNodeTexNoise", i_Scale=420.0, i_Detail=1.0, i_Roughness=0.5)
    L_(tc.outputs["Object"], peel.inputs["Vector"])
    vor = _n(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", i_Scale=45.0)
    L_(tc.outputs["Object"], vor.inputs["Vector"])
    sw = _n(nt, "ShaderNodeMapRange", i_From_Min=0.0, i_From_Max=0.004, i_To_Min=1.0, i_To_Max=0.0)
    L_(vor.outputs["Distance"], sw.inputs["Value"])
    alt = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); alt.inputs[1].default_value = 0.12   # peel + swirls (sutiles: de cerca se veían como red de rayas)
    L_(sw.outputs["Result"], alt.inputs[0]); L_(peel.outputs["Fac"], alt.inputs[2])
    bump = _n(nt, "ShaderNodeBump", i_Strength=0.04, i_Distance=0.0004)
    L_(alt.outputs[0], bump.inputs["Height"])
    L_(bump.outputs["Normal"], p.inputs["Coat Normal"])
    # polvo en estribos/defensas (abajo de 35 cm): ahí la laca se ve un poco más opaca
    sep = _n(nt, "ShaderNodeSeparateXYZ"); L_(tc.outputs["Object"], sep.inputs[0])
    baja = _n(nt, "ShaderNodeMapRange", i_From_Min=0.35, i_From_Max=0.08, i_To_Min=0.0, i_To_Max=1.0)
    L_(sep.outputs["Z"], baja.inputs["Value"])
    nz = _n(nt, "ShaderNodeTexNoise", i_Scale=7.0, i_Detail=8.0); L_(tc.outputs["Object"], nz.inputs["Vector"])
    md = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); L_(baja.outputs["Result"], md.inputs[0]); L_(nz.outputs["Fac"], md.inputs[1])
    cr = _n(nt, "ShaderNodeMapRange", i_From_Min=0.0, i_From_Max=1.0, i_To_Min=0.03, i_To_Max=0.22)
    L_(md.outputs[0], cr.inputs["Value"])
    salida = cr.outputs["Result"]
    # película de polvo en superficies de arriba (cofre/techo) + motitas: la laca se apaga un poco en manchas
    geo = _n(nt, "ShaderNodeNewGeometry"); sn = _n(nt, "ShaderNodeSeparateXYZ"); L_(geo.outputs["Normal"], sn.inputs[0])
    arriba = _n(nt, "ShaderNodeMapRange", i_From_Min=0.5, i_From_Max=0.9, i_To_Min=0.0, i_To_Max=1.0); L_(sn.outputs["Z"], arriba.inputs["Value"])
    pz = _n(nt, "ShaderNodeTexNoise", i_Scale=2.5, i_Detail=6.0); L_(tc.outputs["Object"], pz.inputs["Vector"])
    pzm = _n(nt, "ShaderNodeMapRange", i_From_Min=0.45, i_From_Max=0.75, i_To_Min=0.0, i_To_Max=0.07); L_(pz.outputs["Fac"], pzm.inputs["Value"])
    mot = _n(nt, "ShaderNodeTexVoronoi", i_Scale=900.0); L_(tc.outputs["Object"], mot.inputs["Vector"])
    motm = _n(nt, "ShaderNodeMapRange", i_From_Min=0.0, i_From_Max=0.06, i_To_Min=0.25, i_To_Max=0.0); L_(mot.outputs["Distance"], motm.inputs["Value"])
    film = _n(nt, "ShaderNodeMath", operation="ADD"); L_(pzm.outputs["Result"], film.inputs[0]); L_(motm.outputs["Result"], film.inputs[1])
    fa = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); L_(film.outputs[0], fa.inputs[0]); L_(arriba.outputs["Result"], fa.inputs[1])
    tot = _n(nt, "ShaderNodeMath", operation="ADD"); L_(salida, tot.inputs[0]); L_(fa.outputs[0], tot.inputs[1])
    salida = tot.outputs[0]
    if m.name in MASCARA_FRANJA:   # vinil: casi sin laca encima -> no se vuelve gris en ángulos rasantes
        cw = _n(nt, "ShaderNodeMath", operation="MULTIPLY_ADD"); cw.inputs[1].default_value = -0.75; cw.inputs[2].default_value = 1.0
        L_(MASCARA_FRANJA[m.name], cw.inputs[0]); L_(cw.outputs[0], p.inputs["Coat Weight"])
    if m.name in MASCARA_FRANJA:   # franjas negro brillante (satinado se veía gris plata con el HDRI)
        fm = _n(nt, "ShaderNodeMath", operation="MULTIPLY"); fm.inputs[1].default_value = 0.06
        L_(MASCARA_FRANJA[m.name], fm.inputs[0])
        mxr = _n(nt, "ShaderNodeMath", operation="MAXIMUM"); L_(salida, mxr.inputs[0]); L_(fm.outputs[0], mxr.inputs[1])
        salida = mxr.outputs[0]
    L_(salida, p.inputs["Coat Roughness"])
    acab = m.get("acabado", "laca")
    if not p.inputs["Coat Weight"].is_linked:
        p.inputs["Coat Weight"].default_value = {"mate": 0.0, "satin": 0.25}.get(acab, 1.0)
    p.inputs["Coat IOR"].default_value = 1.5
    p.inputs["Specular IOR Level"].default_value = 0.12   # el brillo lo da la laca, no la base (quita la neblina gris)


def ensuciar(m, p, color, cantidad, rough_add, escala=6.0):
    """mezcla polvo/brake dust en manchas suaves"""
    nt = m.node_tree; L_ = nt.links.new
    tc = _n(nt, "ShaderNodeTexCoord", object=ref)
    nz = _n(nt, "ShaderNodeTexNoise", i_Scale=escala, i_Detail=6.0)
    L_(tc.outputs["Object"], nz.inputs["Vector"])
    mr = _n(nt, "ShaderNodeMapRange", i_From_Min=0.35, i_From_Max=0.65, i_To_Min=0.0, i_To_Max=cantidad)
    L_(nz.outputs["Fac"], mr.inputs["Value"])
    mix = _n(nt, "ShaderNodeMix", data_type="RGBA")
    L_(mr.outputs["Result"], mix.inputs["Factor"])
    bc = p.inputs["Base Color"]
    if bc.is_linked:
        L_(bc.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = bc.default_value
    mix.inputs[7].default_value = (*color, 1)
    L_(mix.outputs[2], bc)
    rg = p.inputs["Roughness"]
    if not rg.is_linked:
        rg.default_value = min(1.0, rg.default_value + rough_add)


for m in bpy.data.materials:
    p_ = bsdf(m)
    es_hule_carroceria = p_ and "rubber" in m.name.lower() and not all(
        any(k in o.name.lower() for k in ("tire", "tyre", "wheel", "llanta")) for o in meshes(objs) if any(sl.material == m for sl in o.material_slots))
    if p_ and (es_hule_carroceria or any(k in m.name.lower() for k in ("undercarriage", "underbody", "chassis", "bajos"))):
        for l in list(p_.inputs["Base Color"].links):
            m.node_tree.links.remove(l)
        p_.inputs["Base Color"].default_value = (0.015, 0.015, 0.016, 1); p_.inputs["Roughness"].default_value = 0.6
        p_.inputs["Metallic"].default_value = 0.0   # los bajos del coche nunca se ven gris claro
    if p_ and "reflector" in m.name.lower() and not p_.inputs["Base Color"].is_linked:
        p_.inputs["Base Color"].default_value = (0.22, 0.22, 0.23, 1); p_.inputs["Roughness"].default_value = 0.18

# 25-dic-2026: rin de textura negra sobre fondo negro (R34 GT500, Silvia) = agujero negro. "rin_acabado": {"mats": [...], "color", "metal", "rough"}
_RA = OVR.get("rin_acabado") or {}
def _en_mats(nm, lista):   # 30-dic-2026: "=Nombre" = solo ese material exacto ("Material" agarraba también Material.001..006 del Anglia)
    return nm in lista or "=" + nm in lista or nm.split(".0")[0] in lista
for m in bpy.data.materials:
    if _RA and bsdf(m) and _en_mats(m.name, _RA["mats"]):
        color_fijo(bsdf(m), _RA.get("color", (0.16, 0.16, 0.17)), _RA.get("metal", 1.0), _RA.get("rough", 0.28)); rines.add(m.name)
        print("RIN acabado:", m.name)

# 29-dic-2026: barril del rin pintado en una textura que comparte con la llanta (Audi RS5 LB: naranja PLANO, sin reflejos).
# "rin_tono": {"mats": [...], "hue": [min, max], "sat_min": 0.4, "metal": 1.0, "rough": 0.18} -> solo los pixeles de ese tono
# se vuelven metal pulido (conservan su color); la llanta (negra/blanca, sin saturación) no cambia.
_RT = OVR.get("rin_tono") or {}
for m in bpy.data.materials:
    _rt_p = bsdf(m) if _RT else None
    if not (_rt_p and _en_mats(m.name, _RT["mats"]) and _rt_p.inputs["Base Color"].is_linked):
        continue
    _rt_nt = m.node_tree; _rt_L = _rt_nt.links.new
    _rt_sep = _rt_nt.nodes.new("ShaderNodeSeparateColor"); _rt_sep.mode = "HSV"
    _rt_L(_rt_p.inputs["Base Color"].links[0].from_socket, _rt_sep.inputs["Color"])
    _rt_h0, _rt_h1 = _RT.get("hue", (0.02, 0.12))
    def _rt_op(op, a, b):
        n = _rt_nt.nodes.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                _rt_L(v, n.inputs[i])
        return n.outputs[0]
    _rt_mask = _rt_op("MULTIPLY", _rt_op("MULTIPLY", _rt_op("GREATER_THAN", _rt_sep.outputs[0], _rt_h0), _rt_op("LESS_THAN", _rt_sep.outputs[0], _rt_h1)),
               _rt_op("GREATER_THAN", _rt_sep.outputs[1], _RT.get("sat_min", 0.4)))
    for _rt_k, _rt_v in (("Metallic", _RT.get("metal", 1.0)), ("Roughness", _RT.get("rough", 0.18))):
        _rt_mx = _rt_nt.nodes.new("ShaderNodeMix"); _rt_mx.data_type = "FLOAT"
        _rt_L(_rt_mask, _rt_mx.inputs["Factor"])
        if _rt_p.inputs[_rt_k].is_linked:
            _rt_src = _rt_p.inputs[_rt_k].links[0].from_socket; _rt_nt.links.remove(_rt_p.inputs[_rt_k].links[0]); _rt_L(_rt_src, _rt_mx.inputs["A"])
        else:
            _rt_mx.inputs["A"].default_value = _rt_p.inputs[_rt_k].default_value
        _rt_mx.inputs["B"].default_value = _rt_v
        _rt_L(_rt_mx.outputs["Result"], _rt_p.inputs[_rt_k])
    print("DEBUGMAT RIN tono:", m.name, (_rt_h0, _rt_h1), "rough", _rt_p.inputs["Roughness"].is_linked)
    try:   # 30-dic-2026: cuántos pixeles de la textura caen en la máscara (en lineal, como los ve el shader)
        import numpy as _rt_np
        _rt_src_n = _rt_sep.inputs["Color"].links[0].from_node
        _rt_img = getattr(_rt_src_n, "image", None)
        print("DEBUGMAT RIN tono src:", m.name, _rt_src_n.bl_idname, _rt_img.name if _rt_img else None,
              _rt_img.colorspace_settings.name if _rt_img else None)
        if _rt_img is not None and _rt_img.size[0] > 0:
            _rt_px = _rt_np.empty(len(_rt_img.pixels), dtype=_rt_np.float32); _rt_img.pixels.foreach_get(_rt_px)
            _rt_px = _rt_px.reshape(-1, 4)[::7, :3]
            if _rt_img.colorspace_settings.name == "sRGB":
                _rt_px = _rt_np.where(_rt_px <= 0.04045, _rt_px / 12.92, ((_rt_px + 0.055) / 1.055) ** 2.4)
            _rt_mxv, _rt_mnv = _rt_px.max(1), _rt_px.min(1); _rt_d = _rt_mxv - _rt_mnv + 1e-9
            _rt_r, _rt_g, _rt_b = _rt_px[:, 0], _rt_px[:, 1], _rt_px[:, 2]
            _rt_hh = _rt_np.where(_rt_mxv == _rt_r, ((_rt_g - _rt_b) / _rt_d) % 6, _rt_np.where(_rt_mxv == _rt_g, (_rt_b - _rt_r) / _rt_d + 2, (_rt_r - _rt_g) / _rt_d + 4)) / 6
            _rt_ss = _rt_np.where(_rt_mxv > 0, _rt_d / (_rt_mxv + 1e-9), 0)
            _rt_sat = _rt_ss > _RT.get("sat_min", 0.4)
            _rt_in = _rt_sat & (_rt_hh > _rt_h0) & (_rt_hh < _rt_h1)
            print("DEBUGMAT RIN tono pix:", m.name, "en mascara %.3f | saturados %.3f | hue saturados p10/50/90 %s" % (
                _rt_in.mean(), _rt_sat.mean(), _rt_np.round(_rt_np.percentile(_rt_hh[_rt_sat], [10, 50, 90]), 3) if _rt_sat.any() else None))
    except Exception as _rt_e:
        print("DEBUGMAT RIN tono pix: error", _rt_e)

for o in meshes(objs):
    if any(sl.material and sl.material.name in pintura for sl in o.material_slots):
        for pg in o.data.polygons:
            pg.use_smooth = True
        wn = o.modifiers.new("NormalesPonderadas", "WEIGHTED_NORMAL"); wn.keep_sharp = True; wn.weight = 50
        try:
            wn.mode = "FACE_AREA_WITH_ANGLE"
        except Exception:
            pass

for m in bpy.data.materials:
    p_ = bsdf(m)
    if p_ and not p_.inputs["Base Color"].is_linked and m.name not in pintura and m.name not in rines \
            and all(abs(v - 0.8) < 0.02 for v in p_.inputs["Base Color"].default_value[:3]) \
            and not any(k in m.name.lower() for k in ("glass", "light", "lens", "chrome", "white", "mirror", "interior", "seat")):
        p_.inputs["Base Color"].default_value = (0.015, 0.015, 0.016, 1); p_.inputs["Roughness"].default_value = 0.55
        print("DEFAULT->negro", m.name)

K_VENT = ("glass", "window", "windshield", "windscreen", "vidrio", "cristal", "parabrisas")
for m in bpy.data.materials:
    p = bsdf(m)
    if not p:
        continue
    nm = m.name.lower()
    es_pintura = m.name in pintura or (any(k in nm for k in ("paint", "carpaint", "car_paint", "pintura")) and not tiene(nm, NO_PINTURA))
    if es_pintura:
        pintura_real(m, p)
    elif (any(k in nm for k in ("tire", "tyre", "llanta", "neum", "reifen"))
          or ("rubber" in nm and all(any(k in o.name.lower() for k in ("tire", "tyre", "wheel", "llanta")) for o in meshes(objs)
                                     if any(sl.material == m for sl in o.material_slots)))) and not tiene(nm, ("rim",)):
        material_llanta(m)          # banda/costado + polvo por cavidades
    elif m.name in rines or (tiene(nm, ("rim", "wheel")) and not any(k in nm for k in ("tire", "tyre", "rubber"))):
        ensuciar(m, p, (0.13, 0.11, 0.09), OVR.get("polvo_rin", 0.7), 0.05, 14.0)        # brake dust en los rines
    elif any(k in nm for k in ("disc", "rotor")):
        ensuciar(m, p, (0.12, 0.07, 0.04), 0.5, 0.2, 20.0)           # discos con óxido ligero
    elif any(k in nm for k in K_VENT) and not any(k in nm for k in K_LUZ):
        # ventanas de vidrio real: se ve el volante y los asientos (antes casi negras/espejo)
        oscuro = any(k in nm for k in ("tint", "black", "balck", "dark", "smoke"))
        for k_ in ("Base Color", "Alpha", "Metallic", "Transmission Weight", "Roughness"):
            for l in list(p.inputs[k_].links):
                m.node_tree.links.remove(l)
        p.inputs["Base Color"].default_value = (0.30, 0.32, 0.33, 1) if oscuro else (0.80, 0.83, 0.83, 1)
        p.inputs["Alpha"].default_value = 1.0; p.inputs["Metallic"].default_value = 0.0
        p.inputs["Transmission Weight"].default_value = 1.0; p.inputs["Roughness"].default_value = 0.0
        p.inputs["IOR"].default_value = 1.45
        print("VENTANA", m.name, "oscura" if oscuro else "clara")

# ------------------------------------------------------------------ MODS de carrocería, vidrios, luces y escape
def mat_carbono(nombre="FibraCarbono"):
    m = bpy.data.materials.get(nombre)
    if m:
        return m
    m = bpy.data.materials.new(nombre); m.use_nodes = True; nt = m.node_tree; p = nt.nodes["Principled BSDF"]
    nt.links.new(carbono_color(nt), p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.35; p.inputs["Coat Weight"].default_value = 1.0; p.inputs["Coat Roughness"].default_value = 0.03
    return m


def _verts_carroceria():
    import numpy as np
    pts = []
    for o in meshes(objs):
        if not any(sl.material and sl.material.name in pintura for sl in o.material_slots):
            continue
        n = len(o.data.vertices); co = np.empty(n * 3, np.float32); o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3); M = np.array(o.matrix_world)
        pts.append(co @ M[:3, :3].T + M[:3, 3])
    return np.concatenate(pts) if pts else np.zeros((0, 3))


def _objeto(nombre, bm, mat, bevel=0.003):
    import bmesh
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(nombre); bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(nombre, me)); ob.data.materials.append(mat)
    for pg in me.polygons:
        pg.use_smooth = True
    bv = ob.modifiers.new("Bisel", "BEVEL"); bv.width = bevel; bv.segments = 2; bv.limit_method = "ANGLE"
    wn = ob.modifiers.new("Normales", "WEIGHTED_NORMAL"); wn.keep_sharp = True
    return ob


def _caja(bm, x0, x1, y0, y1, z0, z1):
    import bmesh
    v = [bm.verts.new((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        bm.faces.new([v[i] for i in f])


def mods_aero():
    import bmesh, numpy as np
    P = _verts_carroceria()
    if len(P) < 100:
        print("MODS aero: sin carrocería pintada"); return
    carb = mat_carbono()
    if MODS.get("aleron"):
        # alerón GT: perfil alar de carbono sobre la tapa trasera, placas laterales y dos soportes
        zona = P[(P[:, 0] > B + 0.10) & (P[:, 0] < B + 0.55) & (np.abs(P[:, 1]) < 0.35)]
        if len(zona):
            deck = float(np.percentile(zona[:, 2], 99))
            h = float(MODS.get("aleron_alto", 0.24)); cuerda = 0.30; esp = 0.032; ang = math.radians(8)
            span = min(W * 0.92, 1.75); xa = B + 0.12; za = deck + h
            bm = bmesh.new(); prof = []
            for i in range(17):   # perfil: borde de ataque redondo al frente (+x), cola fina atrás
                t = i / 16; xx = t * cuerda; th = esp * (2.9 * math.sqrt(max(t, 1e-6)) - 1.26 * t - 3.5 * t * t + 2.8 * t ** 3 - 1.0 * t ** 4)
                prof.append((xx, th))
            # ala invertida (empuja hacia abajo): cara de arriba casi plana, la curva va abajo
            prof = [(xx, th * 0.38) for xx, th in prof] + [(xx, -th * 0.62) for xx, th in reversed(prof[1:-1])]
            secs = []
            for yy in (-span / 2, span / 2):
                fila = []
                for xx, zz in prof:
                    xr = cuerda - xx                                   # ataque hacia el frente
                    X = xa + xr * math.cos(ang); Z = za + (zz + (cuerda - xr) * math.sin(ang))
                    fila.append(bm.verts.new((X, yy, Z)))
                secs.append(fila)
            n = len(prof)
            for i in range(n):
                bm.faces.new((secs[0][i], secs[0][(i + 1) % n], secs[1][(i + 1) % n], secs[1][i]))
            bm.faces.new(secs[0][::-1]); bm.faces.new(secs[1])
            _objeto("AleronGT", bm, carb, 0.002)
            bm = bmesh.new()
            for sgn in (-1, 1):   # placas laterales
                _caja(bm, xa - 0.04, xa + cuerda + 0.03, sgn * span / 2 - 0.004, sgn * span / 2 + 0.004, za - 0.10, za + 0.11)
            for yy in (-0.32, 0.32):   # soportes (se meten 2 cm en la tapa)
                zs = P[(np.abs(P[:, 1] - yy) < 0.05) & (P[:, 0] > xa) & (P[:, 0] < xa + cuerda)]
                z0 = float(np.percentile(zs[:, 2], 95)) - 0.02 if len(zs) else deck - 0.02
                _caja(bm, xa + 0.08, xa + 0.20, yy - 0.006, yy + 0.006, z0, za + 0.01)
            _objeto("AleronPlacas", bm, carb, 0.002)
            print(f"MODS aero: alerón GT a {h * 100:.0f} cm sobre la tapa (deck z={deck:.2f}), envergadura {span:.2f} m")
    if MODS.get("splitter"):
        # splitter: lámina de carbono bajo la defensa que sigue la forma del frente y sale 5 cm
        fr = P[P[:, 0] > F - 0.45]
        zb = float(np.percentile(fr[:, 2], 1))
        bajo = fr[fr[:, 2] < zb + 0.10]
        ys = np.linspace(bajo[:, 1].min() + 0.02, bajo[:, 1].max() - 0.02, 24)
        borde = []
        for yy in ys:
            q = bajo[np.abs(bajo[:, 1] - yy) < 0.06]
            if len(q):
                borde.append((float(q[:, 0].max()) + 0.05, float(yy)))
        if len(borde) > 6:
            bm = bmesh.new(); xb = F - 0.45
            top = [bm.verts.new((x, y, zb)) for x, y in borde]; bot = [bm.verts.new((x, y, zb - 0.012)) for x, y in borde]
            t0, t1 = bm.verts.new((xb, borde[0][1], zb)), bm.verts.new((xb, borde[-1][1], zb))
            b0, b1 = bm.verts.new((xb, borde[0][1], zb - 0.012)), bm.verts.new((xb, borde[-1][1], zb - 0.012))
            bm.faces.new([t0] + top + [t1]); bm.faces.new(([b0] + bot + [b1])[::-1])
            for i in range(len(top) - 1):
                bm.faces.new((top[i], bot[i], bot[i + 1], top[i + 1]))
            bm.faces.new((t0, b0, bot[0], top[0])); bm.faces.new((top[-1], bot[-1], b1, t1)); bm.faces.new((t1, b1, b0, t0))
            _objeto("Splitter", bm, carb, 0.002)
            print(f"MODS aero: splitter a z={zb:.3f}")


def mods_vidrios_luces():
    if MODS.get("polarizado"):
        for m in bpy.data.materials:
            p = bsdf(m); nm = m.name.lower()
            if not p or not any(k in nm for k in K_VENT) or any(k in nm for k in K_LUZ):
                continue
            p.inputs["Base Color"].default_value = (0.10, 0.105, 0.11, 1)
            if MODS.get("franja_parabrisas"):   # franja negra arriba del parabrisas (solo caras que miran al frente)
                nt = m.node_tree; out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
                tc = nt.nodes.new("ShaderNodeTexCoord"); tc.object = ref; sp = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sp.inputs[0])
                ge = nt.nodes.new("ShaderNodeNewGeometry"); sn = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(ge.outputs["Normal"], sn.inputs[0])
                g1 = nt.nodes.new("ShaderNodeMath"); g1.operation = "GREATER_THAN"; g1.inputs[1].default_value = H - 0.15; nt.links.new(sp.outputs["Z"], g1.inputs[0])
                g2 = nt.nodes.new("ShaderNodeMath"); g2.operation = "GREATER_THAN"; g2.inputs[1].default_value = 0.3; nt.links.new(sn.outputs["X"], g2.inputs[0])
                mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; nt.links.new(g1.outputs[0], mu.inputs[0]); nt.links.new(g2.outputs[0], mu.inputs[1])
                ng = nt.nodes.new("ShaderNodeBsdfPrincipled"); ng.inputs["Base Color"].default_value = (0.006, 0.006, 0.007, 1); ng.inputs["Roughness"].default_value = 0.25
                ms = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(mu.outputs[0], ms.inputs[0]); nt.links.new(p.outputs[0], ms.inputs[1]); nt.links.new(ng.outputs[0], ms.inputs[2])
                nt.links.new(ms.outputs[0], out.inputs["Surface"])
            print("MODS vidrio polarizado:", m.name)
    if MODS.get("escape_titanio"):
        tit = bpy.data.materials.new("TitanioQuemado"); tit.use_nodes = True; pt = tit.node_tree.nodes["Principled BSDF"]
        pt.inputs["Base Color"].default_value = (0.55, 0.52, 0.50, 1); pt.inputs["Metallic"].default_value = 1.0; pt.inputs["Roughness"].default_value = 0.18
        try:
            pt.inputs["Thin Film Thickness"].default_value = 330.0; pt.inputs["Thin Film IOR"].default_value = 2.2   # tornasol azul/morado/dorado
        except KeyError:
            pt.inputs["Base Color"].default_value = (0.35, 0.30, 0.55, 1)
        n = 0
        for o in meshes(objs):
            if any(k in txt_(o) for k in ("exhaust", "muffler", "tailpipe", "pipe_tip", "exhaust_tip", "auspuff", "escape")):
                for sl in o.material_slots:
                    if sl.material and sl.material.name not in pintura:
                        sl.material = tit; n += 1
        print("MODS escape de titanio quemado:", n, "materiales")
    if MODS.get("underglow"):
        lu = bpy.data.lights.new("Underglow", "AREA"); lu.shape = "RECTANGLE"; lu.size = L * 0.62; lu.size_y = W * 0.55
        lu.color = tuple(MODS["underglow"]); lu.energy = float(MODS.get("underglow_w", 90))
        ob = link(bpy.data.objects.new("Underglow", lu)); ob.location = (0, 0, 0.07)   # apunta hacia abajo (-Z)
        print("MODS underglow", MODS["underglow"])


mods_aero()
mods_vidrios_luces()

if getattr(A, "dump", False):
    # inventario de materiales para configurar `mats` de luces en modelos.json (faros, calaveras, direccionales...)
    usos = {}
    for o in meshes(objs):
        for sl in o.material_slots:
            if sl.material:
                usos.setdefault(sl.material.name, []).append(o.name)
    for nm, obs in sorted(usos.items()):
        m = bpy.data.materials[nm]; p = bsdf(m)
        col = tuple(round(v, 2) for v in p.inputs["Base Color"].default_value[:3]) if p else None
        em = round(p.inputs["Emission Strength"].default_value, 2) if p else None
        tr = round(p.inputs["Transmission Weight"].default_value, 2) if p else None
        tex = bool(p and p.inputs["Base Color"].is_linked)
        _os = [bpy.data.objects[o] for o in set(obs) if o in bpy.data.objects]
        _a, _b = bbox(_os) if _os else (Vector(), Vector())
        _cx = [((lambda q: (q[0].x + q[1].x) / 2)(bbox([o]))) for o in _os]
        pos = f"x {_a.x:+.2f}..{_b.x:+.2f} z {_a.z:.2f}..{_b.z:.2f} adelante {sum(c > 0 for c in _cx)} atras {sum(c <= 0 for c in _cx)}"   # frente = +x (ya orientado)
        print(f"MAT {nm} | objs {len(obs)} ({', '.join(sorted(set(obs))[:3])}) | color {col} tex {tex} | emit {em} | trans {tr} | {pos}")
    sys.exit(0)

if PLAN.get("debug_materiales"):
    import colorsys, zlib
    for i, m in enumerate(sorted({sl.material for o in meshes(objs) for sl in o.material_slots if sl.material}, key=lambda x: x.name)):
        h = (zlib.crc32(m.name.encode()) % 360) / 360.0
        col = colorsys.hsv_to_rgb(h, 0.85, 0.9)
        m.use_nodes = True; nt_ = m.node_tree
        out_ = next((n for n in nt_.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt_.nodes.new("ShaderNodeOutputMaterial")
        em_ = nt_.nodes.new("ShaderNodeEmission"); em_.inputs["Color"].default_value = (*col, 1); em_.inputs["Strength"].default_value = 1.0
        nt_.links.new(em_.outputs[0], out_.inputs["Surface"])
        print(f"DEBUGMAT {m.name} rgb={tuple(round(c * 255) for c in col)}")

# ------------------------------------------------------------------ escenario
ESC = PLAN.get("escenario", "estudio")       # estudio (fondo negro) | exterior (HDRI real visible)
TOMA_FX = SHOT.get("mov", 1.0)                # multiplicador de recorrido de cámara (más = más rápido)
world = bpy.data.worlds.new("Mundo")
sc.world = world
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
wn.clear()
out = wn.new("ShaderNodeOutputWorld")
HDRI = PLAN.get("hdri_" + SHOT["momento"]) if SHOT.get("momento") else PLAN.get("hdri")
if ESC == "exterior" and HDRI and os.path.exists(HDRI):
    tcw = wn.new("ShaderNodeTexCoord"); mp_ = wn.new("ShaderNodeMapping")
    mp_.inputs["Rotation"].default_value[2] = math.radians(PLAN.get("hdri_rot", 0))
    env = wn.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(HDRI)
    bgw = wn.new("ShaderNodeBackground"); bgw.inputs["Strength"].default_value = PLAN.get("hdri_fuerza", 1.0)
    wl.new(tcw.outputs["Generated"], mp_.inputs["Vector"]); wl.new(mp_.outputs["Vector"], env.inputs["Vector"])
    wl.new(env.outputs["Color"], bgw.inputs["Color"]); wl.new(bgw.outputs["Background"], out.inputs["Surface"])
else:
    ESC = "estudio"
    bg = wn.new("ShaderNodeBackground"); bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1)
    fill = wn.new("ShaderNodeBackground"); fill.inputs["Color"].default_value = (0.6, 0.62, 0.66, 1)
    fill.inputs["Strength"].default_value = 0.04
    if PLAN.get("hdri_estudio") and os.path.exists(PLAN["hdri_estudio"]):
        # reflejos reales: la pintura refleja un estudio fotográfico de verdad (softboxes, paredes, techo),
        # pero la cámara sigue viendo negro. Sin esto la pintura se ve como plástico.
        envs = wn.new("ShaderNodeTexEnvironment"); envs.image = bpy.data.images.load(PLAN["hdri_estudio"])
        tcs = wn.new("ShaderNodeTexCoord"); mps = wn.new("ShaderNodeMapping")
        mps.inputs["Rotation"].default_value[2] = math.radians(PLAN.get("hdri_rot", 0))
        wl.new(tcs.outputs["Generated"], mps.inputs["Vector"]); wl.new(mps.outputs["Vector"], envs.inputs["Vector"])
        wl.new(envs.outputs["Color"], fill.inputs["Color"])
        fill.inputs["Strength"].default_value = PLAN.get("hdri_estudio_fuerza", 1.0)
        print("HDRI estudio para reflejos:", PLAN["hdri_estudio"])
    if PLAN.get("hdri_estudio") and os.path.exists(PLAN["hdri_estudio"]):
        refl = wn.new("ShaderNodeBackground"); wl.new(envs.outputs["Color"], refl.inputs["Color"])
        refl.inputs["Strength"].default_value = PLAN.get("hdri_reflejo_fuerza", 3.0)
        lpg = wn.new("ShaderNodeLightPath"); mg = wn.new("ShaderNodeMixShader")
        wl.new(lpg.outputs["Is Glossy Ray"], mg.inputs["Fac"])
        wl.new(fill.outputs["Background"], mg.inputs[1]); wl.new(refl.outputs["Background"], mg.inputs[2])
        fill = type("F", (), {"outputs": {"Background": mg.outputs["Shader"]}})()
    lp = wn.new("ShaderNodeLightPath"); mix = wn.new("ShaderNodeMixShader")
    wl.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    wl.new(fill.outputs["Background"], mix.inputs[1])   # relleno tenue para que nada quede 100% negro
    wl.new(bg.outputs["Background"], mix.inputs[2])     # la cámara ve negro
    wl.new(mix.outputs["Shader"], out.inputs["Surface"])

# Piso: en estudio oscuro y satinado que se pierde a negro; en exterior atrapa-sombras invisible
piso = bpy.data.materials.new("Piso"); piso.use_nodes = True
nt = piso.node_tree; P = nt.nodes["Principled BSDF"]
# piso de estudio pulido (epóxico): refleja el coche nítido pero un poco difuso -> el coche "pisa" su reflejo
P.inputs["Base Color"].default_value = (0.006, 0.006, 0.007, 1)
P.inputs["Roughness"].default_value = 0.2
P.inputs["Specular IOR Level"].default_value = 0.5
tc = nt.nodes.new("ShaderNodeTexCoord")
# textura sutil del piso que se desplaza en las tomas "manejando" (da sensación de velocidad en los reflejos)
mpf = nt.nodes.new("ShaderNodeMapping"); nz = nt.nodes.new("ShaderNodeTexNoise")
nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 8
rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.24; rr.inputs["To Max"].default_value = 0.40
nt.links.new(tc.outputs["Object"], mpf.inputs["Vector"]); nt.links.new(mpf.outputs["Vector"], nz.inputs["Vector"])
nt.links.new(nz.outputs["Fac"], rr.inputs["Value"]); nt.links.new(rr.outputs["Result"], P.inputs["Roughness"])
vl = nt.nodes.new("ShaderNodeVectorMath"); vl.operation = "LENGTH"
mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 3; mr.inputs["From Max"].default_value = 10
blk = nt.nodes.new("ShaderNodeBsdfDiffuse"); blk.inputs["Color"].default_value = (0, 0, 0, 1)
ms = nt.nodes.new("ShaderNodeMixShader"); outm = nt.nodes["Material Output"]
nt.links.new(tc.outputs["Object"], vl.inputs[0]); nt.links.new(vl.outputs["Value"], mr.inputs["Value"])
nt.links.new(mr.outputs["Result"], ms.inputs["Fac"])
nt.links.new(P.outputs["BSDF"], ms.inputs[1]); nt.links.new(blk.outputs["BSDF"], ms.inputs[2])
nt.links.new(ms.outputs["Shader"], outm.inputs["Surface"])
# contacto: oclusión ambiental oscurece y quita brillo justo debajo de las llantas y el coche
ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.35; ao.samples = 16
inv_ao = nt.nodes.new("ShaderNodeMath"); inv_ao.operation = "SUBTRACT"; inv_ao.inputs[0].default_value = 1.0
nt.links.new(ao.outputs["AO"], inv_ao.inputs[1])
mx_ao = nt.nodes.new("ShaderNodeMath"); mx_ao.operation = "MAXIMUM"
nt.links.new(inv_ao.outputs[0], mx_ao.inputs[0]); nt.links.new(mr.outputs["Result"], mx_ao.inputs[1])
nt.links.new(mx_ao.outputs[0], ms.inputs["Fac"])
# manchas/huellas cerca del coche: zonas más mate en el piso pulido
smg = nt.nodes.new("ShaderNodeTexNoise"); smg.inputs["Scale"].default_value = 1.2; smg.inputs["Detail"].default_value = 10
nt.links.new(tc.outputs["Object"], smg.inputs["Vector"])
smr = nt.nodes.new("ShaderNodeMapRange"); smr.inputs["From Min"].default_value = 0.55; smr.inputs["From Max"].default_value = 0.75
smr.inputs["To Min"].default_value = 0.0; smr.inputs["To Max"].default_value = 0.18
nt.links.new(smg.outputs["Fac"], smr.inputs["Value"])
near = nt.nodes.new("ShaderNodeMapRange"); near.inputs["From Min"].default_value = 2.0; near.inputs["From Max"].default_value = 4.5
near.inputs["To Min"].default_value = 1.0; near.inputs["To Max"].default_value = 0.0
nt.links.new(vl.outputs["Value"], near.inputs["Value"])
smm = nt.nodes.new("ShaderNodeMath"); smm.operation = "MULTIPLY"
nt.links.new(smr.outputs["Result"], smm.inputs[0]); nt.links.new(near.outputs["Result"], smm.inputs[1])
rsum = nt.nodes.new("ShaderNodeMath"); rsum.operation = "ADD"
nt.links.new(rr.outputs["Result"], rsum.inputs[0]); nt.links.new(smm.outputs[0], rsum.inputs[1])
nt.links.new(rsum.outputs[0], P.inputs["Roughness"])
P.inputs["Specular IOR Level"].default_value = 0.22


def ciclorama(R0=7.0, Rc=4.5, Hw=14.0, seg=128):
    """estudio infinito: el piso se curva hacia la pared (sin línea de horizonte)"""
    import bmesh
    prof = [(r, 0.0) for r in (0.4, 1, 2, 3, 4, 5, 6, R0)]
    for i in range(1, 17):
        a = math.radians(90 * i / 16)
        prof.append((R0 + Rc * math.sin(a), Rc * (1 - math.cos(a))))
    prof.append((R0 + Rc, Hw))
    def malla(nombre, desde, hasta, centro):
        bm = bmesh.new()
        cen = bm.verts.new((0, 0, 0)) if centro else None
        sub = prof[desde:hasta + 1]
        rings = [[bm.verts.new((r * math.cos(2 * math.pi * j / seg), r * math.sin(2 * math.pi * j / seg), z)) for r, z in sub] for j in range(seg)]
        for j in range(seg):
            a_, b_ = rings[j], rings[(j + 1) % seg]
            if centro:
                bm.faces.new((cen, a_[0], b_[0]))
            for i in range(len(sub) - 1):
                bm.faces.new((a_[i], a_[i + 1], b_[i + 1], b_[i]))
        me = bpy.data.meshes.new(nombre); bm.to_mesh(me); bm.free()
        for pg in me.polygons:   # normales hacia adentro/arriba
            c = pg.center
            if Vector((-c.x, -c.y, 3.0 - c.z)).dot(pg.normal) < 0:
                pg.flip()
            pg.use_smooth = True
        return link(bpy.data.objects.new(nombre, me))
    i0 = len([1 for r, z in prof if z == 0.0]) - 1
    piso_o = malla("Piso", 0, i0, True)
    cur = malla("Curva", i0, len(prof) - 1, False)
    # la curva/pared la ve la cámara, pero NO tapa el HDRI de estudio en los reflejos de la pintura
    cur.visible_glossy = False; cur.visible_diffuse = False
    return piso_o, cur


if ESC == "exterior":
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0))
    suelo = bpy.context.object
else:
    suelo, curva = ciclorama()
    curva.data.materials.append(piso)
    # oscurece gradual con distancia + altura: piso -> curva -> pared, sin corte
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sep.inputs[0])
    zz = nt.nodes.new("ShaderNodeMath"); zz.operation = "MULTIPLY_ADD"
    nt.links.new(sep.outputs["Z"], zz.inputs[0]); zz.inputs[1].default_value = 1.6; nt.links.new(vl.outputs["Value"], zz.inputs[2])
    nt.links.new(zz.outputs[0], mr.inputs["Value"])
    mr.inputs["From Min"].default_value = 4.0; mr.inputs["From Max"].default_value = 17.0
    mr.inputs["To Max"].default_value = 0.96
suelo.data.materials.append(piso)
if ESC == "exterior":
    suelo.is_shadow_catcher = True


def softbox(name, loc, size, size_y, energy, target=(0, 0, 0.6), color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"; ld.size = size; ld.size_y = size_y
    ld.energy, ld.color = energy * (0.25 if ESC == "exterior" else 1.0) * PLAN.get("luz", 0.6 if PLAN.get("hdri_estudio") else 1.0), color
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = False
    ob.visible_glossy = False   # el reflejo lo da la tarjeta con forma (abajo), no un rectángulo plano quemado
    if not PLAN.get("sin_tarjetas"):
        tarjeta(name, loc, size, size_y, ld.energy * PLAN.get("tarjeta_" + name, 1.0), target, color, tiras=PLAN.get("tiras_" + name, 1))
    return ob


_tarjeta_mats = {}


def tarjeta(name, loc, sx, sy, energy, target, color, tiras=1):
    """softbox visible solo en reflejos: centro caliente, bordes que caen, costuras del difusor"""
    mt = bpy.data.materials.new("Tarjeta_" + name); mt.use_nodes = True
    tn = mt.node_tree; tn.nodes.clear(); L_ = tn.links.new
    o_ = tn.nodes.new("ShaderNodeOutputMaterial"); em = tn.nodes.new("ShaderNodeEmission")
    tc_ = tn.nodes.new("ShaderNodeTexCoord"); sp = tn.nodes.new("ShaderNodeSeparateXYZ")
    L_(tc_.outputs["UV"], sp.inputs[0])
    def borde(sock, pot):   # 1 en el centro, cae a 0 en los bordes
        a = tn.nodes.new("ShaderNodeMath"); a.operation = "MULTIPLY_ADD"; a.inputs[1].default_value = 2; a.inputs[2].default_value = -1
        L_(sock, a.inputs[0])
        b = tn.nodes.new("ShaderNodeMath"); b.operation = "POWER"; b.inputs[1].default_value = pot; L_(a.outputs[0], b.inputs[0])
        b2 = tn.nodes.new("ShaderNodeMath"); b2.operation = "ABSOLUTE"; L_(b.outputs[0], b2.inputs[0])
        c = tn.nodes.new("ShaderNodeMath"); c.operation = "SUBTRACT"; c.inputs[0].default_value = 1; L_(b2.outputs[0], c.inputs[1])
        return c.outputs[0]
    fx_ = borde(sp.outputs["X"], 18.0); fy_ = borde(sp.outputs["Y"], 10.0)
    m1 = tn.nodes.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; L_(fx_, m1.inputs[0]); L_(fy_, m1.inputs[1])
    sock = m1.outputs[0]
    if tiras > 1:   # varias tiras separadas por huecos oscuros (como un techo de tubos de luz)
        w_ = tn.nodes.new("ShaderNodeMath"); w_.operation = "MULTIPLY"; w_.inputs[1].default_value = tiras; L_(sp.outputs["X"], w_.inputs[0])
        fr = tn.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"; L_(w_.outputs[0], fr.inputs[0])
        st = borde(fr.outputs[0], 8.0)
        m2 = tn.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; L_(sock, m2.inputs[0]); L_(st, m2.inputs[1]); sock = m2.outputs[0]
    k_ = tn.nodes.new("ShaderNodeMath"); k_.operation = "MULTIPLY"
    k_.inputs[1].default_value = energy / (math.pi * sx * sy) * 1.6   # misma brillantez que la luz de área
    L_(sock, k_.inputs[0]); L_(k_.outputs[0], em.inputs["Strength"])
    em.inputs["Color"].default_value = (*color, 1)
    L_(em.outputs["Emission"], o_.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
    pl = bpy.context.object; pl.name = "Tarjeta_" + name
    pl.scale = (sx, sy, 1); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    pl.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("Z", "Y").to_euler()
    pl.data.materials.append(mt)
    pl.visible_camera = False; pl.visible_diffuse = False; pl.visible_shadow = False
    try:
        rc = bpy.data.collections.get("Receptores")
        if rc is None:
            rc = bpy.data.collections.new("Receptores")
            for o_ in meshes(objs):
                mats_ = {sl.material.name for sl in o_.material_slots if sl.material}
                if mats_ & (pintura | rines):
                    rc.objects.link(o_)
        pl.light_linking.receiver_collection = rc
    except Exception as e:
        print("sin light linking:", e)
    pl.visible_volume_scatter = False; pl.visible_transmission = True
    return pl


if ESC == "estudio":   # en locación solo alumbra el HDRI (luz y reflejos del lugar)
    # Iluminación de estudio de autos: cenital grande + tiras laterales + contraluz + relleno frontal
    PLAN.setdefault("tiras_Cenital", 3)
    PLAN.setdefault("tarjeta_Cenital", 0.4)   # reflejo del techo de luz más tenue: sin parches blancos en cofre/salpicadera
    softbox("Cenital", (0.3, 0, H + 3.2), 2.2, L * 1.25, 1100, (0.3, 0, 0))
    # luz tenue dentro de la cabina: por las ventanas se distingue el volante y los asientos
    _li = bpy.data.lights.new("Cabina", "POINT"); _li.energy = 2 * PLAN.get("luz", 0.6 if PLAN.get("hdri_estudio") else 1.0); _li.shadow_soft_size = 0.6
    _lo = link(bpy.data.objects.new("Cabina", _li)); _lo.location = ((mn.x + mx.x) / 2 - L * 0.08, 0, H * 0.7)
    _lo.visible_glossy = False; _lo.visible_camera = False
    softbox("TiraIzq", (L * 0.55, W * 2.2, 1.6), 0.5, 3.2, 420, (0, 0, 0.7))
    softbox("TiraDer", (-L * 0.55, -W * 2.2, 1.6), 0.5, 3.2, 420, (0, 0, 0.7))
    softbox("Contra", (-L * 1.6, 0, 3.0), 3.0, 1.2, 380, (0, 0, 0.6))
    softbox("Frente", (L * 1.7, -W * 0.8, 2.6), 1.6, 0.9, 160, (0, 0, 0.6))   # alto: su reflejo no se cuela bajo el coche
    # rim light: dos tiras detrás a los lados que dibujan la silueta contra el fondo negro (separa coche y fondo)
    softbox("RimIzq", (-L * 0.75, W * 1.9, 1.5), 0.35, 2.4, 300, (0.2, 0, 0.75))
    softbox("RimDer", (-L * 0.75, -W * 1.9, 1.5), 0.35, 2.4, 300, (0.2, 0, 0.75))
    if SHOT["name"] in ("frente", "reveal34", "emblema", "faro", "faro_on", "popup"):   # el frente nunca casi negro
        softbox("RellenoFrente", (L * 1.4, -W * 0.3, 0.9), 1.4, 0.6, 140, (L * 0.4, 0, 0.5))
    if SHOT["name"] == "cenital_gira":   # reflejo de softbox en cofre y techo vistos desde arriba (si no, se ve de juguete)
        softbox("CenitalRefl", (L * 0.35, -W * 0.9, H + 4.2), 1.8, L * 0.9, 500, (0, 0, 0.3))

# ------------------------------------------------------------------ ruedas que giran (tomas "manejando")
def txt(o):
    return (o.name + " " + " ".join(s.material.name for s in o.material_slots if s.material)).lower()


RUEDAS = []
for o in meshes(objs):
    tt_ = txt(o)
    if any(k in tt_ for k in ("wheel", "tire", "tyre", "rim", "rueda", "llanta", "disc")) and \
            not any(k in tt_ for k in ("caliper", "brake_c", "steer", "volante", "arch", "well", "fender", "cover", "spare")):
        a, b = bbox([o]); d = b - a
        if d.x < L * 0.3 and d.y < W * 0.45 and 0.2 < d.z < H * 0.75:
            RUEDAS.append(o)


K_LL = ("tire", "tyre", "llanta", "neum", "reifen", "pneu")


def grupos_ruedas():
    gs = []
    for o in RUEDAS:
        c = sum(bbox([o]), Vector()) / 2
        g = next((g_ for g_ in gs if (g_[0] - c).length < 0.35), None)
        if g: g[1].append(o)
        else: gs.append([c, [o]])
    return gs


def ruedas_reales():
    """pasarruedas, frenos visibles, 4 rines iguales, llantas con material real"""
    gs = grupos_ruedas()
    cx = (mn.x + mx.x) / 2
    mat_pr = bpy.data.materials.new("Pasarruedas"); mat_pr.use_nodes = True
    pp = mat_pr.node_tree.nodes["Principled BSDF"]
    pp.inputs["Base Color"].default_value = (0.012, 0.012, 0.013, 1); pp.inputs["Roughness"].default_value = 0.92
    rin_frente = None
    for c, obs in gs:
        llantas = [o for o in obs if any(k in txt(o) for k in K_LL)] or obs
        a_, b_ = bbox(llantas); R = (b_.z - a_.z) / 2; wt = b_.y - a_.y
        lado = 1 if c.y > 0 else -1
        # forro del pasarruedas: arco detrás/arriba de la llanta + tapa interior (no se ve hueco negro infinito)
        import bmesh
        bm = bmesh.new(); seg = 40; Rr = R + 0.035; ww = wt + 0.05
        # 25-dic-2026: el forro llegaba 2.5 cm MÁS AFUERA que la llanta: en salpicaderas recortadas (Ferrari 296 GT3) se veía un
        # arco negro encima de la carrocería. Ahora termina 5 cm adentro de la cara de la llanta. "sin_pasarruedas": el modelo trae el suyo
        afuera = max(0.2, 1.0 - 0.075 / ww)
        poner_forro = not OVR.get("sin_pasarruedas")
        anillos = []
        for i in range(seg + 1):
            t = math.radians(8 + 164 * i / seg)
            anillos.append([bm.verts.new((c.x + Rr * math.cos(t), c.y + lado * (yy - 0.5) * ww, c.z + Rr * math.sin(t))) for yy in (0.0, afuera)])
        for i in range(seg):
            bm.faces.new((anillos[i][0], anillos[i + 1][0], anillos[i + 1][1], anillos[i][1]))
        yin = c.y - lado * (ww / 2)
        cen_v = bm.verts.new((c.x, yin, c.z))
        circ = [bm.verts.new((c.x + Rr * math.cos(2 * math.pi * i / 40), yin, c.z + Rr * math.sin(2 * math.pi * i / 40))) for i in range(40)]
        for i in range(40):
            bm.faces.new((cen_v, circ[i], circ[(i + 1) % 40]))
        me = bpy.data.meshes.new("Pasarruedas"); bm.to_mesh(me); bm.free()
        if poner_forro:
            ob = link(bpy.data.objects.new("Pasarruedas", me)); ob.data.materials.append(mat_pr)
        # rin del eje delantero = referencia para que los 4 sean iguales
        rines_g = [o for o in obs if not any(k in txt(o) for k in K_LL + ("brake", "caliper", "disc", "rotor", "lug", "nut", "bolt"))]
        if c.x > cx and rines_g and rin_frente is None:
            big = max(rines_g, key=lambda o: len(o.data.polygons))
            rin_frente = max((sl.material for sl in big.material_slots if sl.material), key=lambda mm: area.get(mm.name, 0), default=None)
        for o in llantas:
            for sl in o.material_slots:
                if sl.material and any(k in sl.material.name.lower() for k in K_LL + ("rubber",)):
                    material_llanta(sl.material)
    # 15-dic-2026 (E30 Pandem): con un solo material para todo lo trasero, la LLANTA trasera (material "Wheel1A", sin "tire" en el
    # nombre) quedó pintada con el metal del rin (beige tipo yeso) y el labio cromado perdió el cromo. Ahora cada pieza trasera copia
    # los materiales de la pieza delantera con la misma forma (medidas y distancia al centro de la rueda); solo si no hay pareja
    # se usa el material del rin delantero.
    frente_ps = []
    for c, obs in gs:
        if c.x > cx:
            for o in obs:
                a_, b_ = bbox([o]); frente_ps.append((o, (b_ - a_), abs((a_.y + b_.y) / 2 - c.y)))
    def pareja(o, c):
        a_, b_ = bbox([o]); d = b_ - a_; off = abs((a_.y + b_.y) / 2 - c.y)
        mejor = min(frente_ps, key=lambda f: abs(f[1].x - d.x) + abs(f[1].y - d.y) + abs(f[1].z - d.z) + abs(f[2] - off), default=None)
        if mejor and abs(mejor[1].x - d.x) + abs(mejor[1].y - d.y) + abs(mejor[1].z - d.z) + abs(mejor[2] - off) < 0.06:
            return mejor[0]
        return None
    if rin_frente or frente_ps:
        n_par = 0
        for c, obs in gs:
            if c.x > cx:
                continue
            for o in obs:
                f = pareja(o, c)
                if f is not None and len(f.material_slots) == len(o.material_slots) and all(sl.material for sl in f.material_slots):
                    for sl, fs in zip(o.material_slots, f.material_slots):
                        sl.material = fs.material
                    n_par += 1
                    continue
                if not rin_frente:
                    continue
                if any(k in txt(o) for k in K_LL + ("brake", "caliper", "disc", "rotor", "lug", "nut", "bolt")):
                    continue
                big_m = max((sl.material for sl in o.material_slots if sl.material), key=lambda mm: area.get(mm.name, 0), default=None)
                for sl in o.material_slots:
                    if sl.material is big_m and big_m is not rin_frente:
                        sl.material = rin_frente
        print("RINES iguales: piezas copiadas de su pareja delantera", n_par, "| resto a", rin_frente.name if rin_frente else None)
    # frenos: caliper de color (rojo si el estilo lo tenía negro) y disco de acero
    for m in bpy.data.materials:
        p = bsdf(m); nm = m.name.lower()
        if not p:
            continue
        if "caliper" in nm or "pinza" in nm:
            col = (LIVERIES.get(LIV) or {}).get("caliper", (0.55, 0.02, 0.015))
            if sum(col) < 0.1:
                col = (0.55, 0.02, 0.015)
            color_fijo(p, col, 0.0, 0.3); p.inputs["Coat Weight"].default_value = 0.8; p.inputs["Coat Roughness"].default_value = 0.08
        elif any(k in nm for k in ("brake_disc", "disc", "rotor")) and "light" not in nm:
            color_fijo(p, (0.32, 0.31, 0.30), 1.0, 0.32)
            # disco ranurado: ranuras finas en diagonal (bump)
            nt_ = m.node_tree; wv = nt_.nodes.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "DIAGONAL"
            wv.inputs["Scale"].default_value = 18.0; wv.inputs["Distortion"].default_value = 0.0
            tcd = nt_.nodes.new("ShaderNodeTexCoord"); nt_.links.new(tcd.outputs["Object"], wv.inputs["Vector"])
            bu = nt_.nodes.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = 0.35
            nt_.links.new(wv.outputs["Fac"], bu.inputs["Height"]); nt_.links.new(bu.outputs["Normal"], p.inputs["Normal"])
    print("RUEDAS reales:", len(gs), "pasarruedas")


def _reparent(o, piv):
    mw = o.matrix_world.copy(); o.parent = piv; o.matrix_parent_inverse = Matrix(); o.matrix_world = mw


def dirigir_ruedas(grados):
    """ruedas delanteras giradas (pose natural, no 'modelo 3D'); calipers/discos de esa rueda giran con ella"""
    if not grados:
        return
    cx = (mn.x + mx.x) / 2
    frente = [o for o in RUEDAS if (sum(bbox([o]), Vector()) / 2).x > cx]
    if not frente:
        return
    grupos = []
    for o in frente:
        c = sum(bbox([o]), Vector()) / 2
        g = next((g_ for g_ in grupos if (g_[0] - c).length < 0.35), None)
        if g: g[1].append(o)
        else: grupos.append([c, [o]])
    for c, obs in grupos:
        extra = [o for o in meshes(objs) if o not in RUEDAS and any(k in txt(o) for k in ("caliper", "brake", "disc", "rotor", "freno"))
                 and (sum(bbox([o]), Vector()) / 2 - c).length < 0.4]
        piv = empty("Direccion", parent=car); piv.matrix_world = Matrix.Translation(Vector((c.x, c.y, c.z)))
        bpy.context.view_layer.update()
        for o in obs + extra:
            _reparent(o, piv)
        base_z = piv.rotation_euler.z
        cuerpo = [o for o in meshes(objs) if o not in RUEDAS and o not in extra
                  and any(sl.material and sl.material.name in pintura for sl in o.material_slots)]
        ang = grados
        while True:
            piv.rotation_euler.z = base_z + math.radians(ang)
            bpy.context.view_layer.update()
            if abs(ang) < 1 or not choca(obs, cuerpo):
                break
            ang -= 2 if ang > 0 else -2
        print("DIRECCION pedida", grados, "-> sin choque", ang)
    bpy.context.view_layer.update()


def choca(llantas, cuerpo):
    """¿alguna llanta atraviesa la carrocería? (BVH de mallas en coordenadas de mundo)"""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    def arbol(o):
        me = o.evaluated_get(dg).to_mesh(); mw = o.matrix_world
        t = BVHTree.FromPolygons([mw @ v.co for v in me.vertices], [tuple(pg.vertices) for pg in me.polygons])
        o.evaluated_get(dg).to_mesh_clear(); return t
    ll = [o for o in llantas if any(k in txt(o) for k in ("tire", "tyre", "rubber", "llanta", "neum", "reifen"))] or llantas
    a_ll = [(o, arbol(o)) for o in ll]
    for c in cuerpo:
        bc_ = bbox([c])
        tc_ = None
        for o, t in a_ll:
            bo = bbox([o])
            if any(bo[1][i] < bc_[0][i] or bo[0][i] > bc_[1][i] for i in range(3)):
                continue
            tc_ = tc_ or arbol(c)
            if t.overlap(tc_):
                return True
    return False


def girar_ruedas(vel):
    dist = vel * (N - 1) / FPS
    for o in RUEDAS:
        a, b = bbox([o]); c = (a + b) / 2; rad = max(0.2, (b.z - a.z) / 2)
        piv = empty(o.name + "_giro", parent=car)
        piv.matrix_world = Matrix.Translation(c)
        bpy.context.view_layer.update()
        _reparent(o, piv)
        piv.rotation_euler.y = 0; piv.keyframe_insert("rotation_euler", frame=1)
        piv.rotation_euler.y = dist / rad; piv.keyframe_insert("rotation_euler", frame=N)
        for fc in piv.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def tiras_en_movimiento(vel):
    """luces de techo que pasan hacia atrás: sus reflejos corren por la carrocería como si el coche avanzara"""
    tira = bpy.data.materials.new("TiraLuz"); tira.use_nodes = True
    pt = tira.node_tree.nodes["Principled BSDF"]
    pt.inputs["Base Color"].default_value = (0, 0, 0, 1)
    pt.inputs["Emission Color"].default_value = (1, 1, 1, 1); pt.inputs["Emission Strength"].default_value = 22
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, H + 2.6))
    o = bpy.context.object; o.scale = (0.35, W * 2.6, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(tira); o.visible_camera = False
    arr = o.modifiers.new("arr", "ARRAY"); arr.use_relative_offset = False; arr.use_constant_offset = True
    arr.constant_offset_displace = (4.0, 0, 0); arr.count = 60
    dist = vel * (N - 1) / FPS
    o.location.x = 60; o.keyframe_insert("location", index=0, frame=1)
    o.location.x = 60 - dist; o.keyframe_insert("location", index=0, frame=N)
    mpf.inputs["Location"].default_value[0] = 0; mpf.inputs["Location"].keyframe_insert("default_value", frame=1)
    mpf.inputs["Location"].default_value[0] = dist; mpf.inputs["Location"].keyframe_insert("default_value", frame=N)
    for ob_ in (o,):
        for fc in ob_.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    for fc in piso.node_tree.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def girar_lento(rps):
    """giro lento y suave de las 4 ruedas (rps vueltas por segundo; negativo = al revés, para el loop)"""
    ang = 2 * math.pi * rps * (N - 1) / FPS
    for o in RUEDAS:
        a, b = bbox([o]); c = (a + b) / 2
        piv = empty(o.name + "_giro", parent=car)
        piv.matrix_world = Matrix.Translation(c)
        bpy.context.view_layer.update()
        _reparent(o, piv)
        piv.rotation_euler.y = 0; piv.keyframe_insert("rotation_euler", frame=1)
        piv.rotation_euler.y = ang; piv.keyframe_insert("rotation_euler", frame=N)
        for fc in piv.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def sin_blur_ruedas():
    """el motion blur "derretía" los rines: las ruedas (y todo lo que cuelga de ellas) nunca llevan blur"""
    n = 0
    for o in bpy.data.objects:
        nm = (o.name + " " + " ".join(sl.material.name for sl in getattr(o, "material_slots", []) if sl.material)).lower()
        if o in RUEDAS or any(k in nm for k in ("wheel", "tire", "tyre", "rim", "rueda", "llanta", "caliper", "disc", "rotor", "brake", "_giro")):
            try:
                o.cycles.use_motion_blur = False; n += 1
            except Exception:
                pass
    print("SIN BLUR en ruedas:", n)


def animar_luces(modo):
    """enciende: 0 -> parpadeo -> 100% en 8 frames; apaga: lo inverso en los últimos 8; apagadas: todo en 0 (de día)"""
    if modo in ("on", None) or not LUCES:
        return
    curva = [(1, 0.4), (3, 0.6), (4, 0.25), (6, 0.9), (8, 1.0)]   # arranca al 40% (no 0): el frame 0 del gancho ya muestra las luces encendidas (si no, sale negro)
    for sk, base in LUCES:
        if modo == "apagadas":
            sk.default_value = 0.0; continue
        for fr, v in curva:
            f_ = fr if modo == "enciende" else N - fr + 1
            sk.default_value = base * v; sk.keyframe_insert("default_value", frame=max(1, min(N, f_)))
    print("LUCES", modo, len(LUCES))


def barrido_luz():
    """una tira de luz recorre la carrocería (solo se ve en los reflejos): movimiento del sujeto sin mover el coche"""
    mt = bpy.data.materials.new("Barrido"); mt.use_nodes = True
    pb = mt.node_tree.nodes["Principled BSDF"]
    pb.inputs["Base Color"].default_value = (0, 0, 0, 1)
    pb.inputs["Emission Color"].default_value = (1, 0.97, 0.92, 1); pb.inputs["Emission Strength"].default_value = 14
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, H + 1.6))
    o = bpy.context.object; o.name = "BarridoLuz"; o.scale = (0.25, W * 3.0, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(mt); o.visible_camera = False; o.visible_diffuse = False; o.visible_shadow = False
    a_, b_ = (F + 1.0, B - 1.0) if not SHOT.get("invertir") else (B - 1.0, F + 1.0)
    o.location.x = a_; o.keyframe_insert("location", index=0, frame=1)
    o.location.x = b_; o.keyframe_insert("location", index=0, frame=N)


def niebla():
    """niebla ligera que se mueve alrededor del coche (volumen de baja densidad)"""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.6))
    o = bpy.context.object; o.name = "Niebla"; o.scale = (L * 2.2, W * 4.0, 1.2)
    mt = bpy.data.materials.new("Niebla"); mt.use_nodes = True; nt_ = mt.node_tree
    nt_.nodes.remove(nt_.nodes["Principled BSDF"])
    vol = nt_.nodes.new("ShaderNodeVolumePrincipled"); vol.inputs["Density"].default_value = 0.0
    nz_ = nt_.nodes.new("ShaderNodeTexNoise"); nz_.inputs["Scale"].default_value = 0.8; nz_.inputs["Detail"].default_value = 3
    mp2 = nt_.nodes.new("ShaderNodeMapping"); tc2 = nt_.nodes.new("ShaderNodeTexCoord")
    mr2 = nt_.nodes.new("ShaderNodeMapRange"); mr2.inputs["From Min"].default_value = 0.45; mr2.inputs["To Max"].default_value = 0.035
    sep2 = nt_.nodes.new("ShaderNodeSeparateXYZ"); alt = nt_.nodes.new("ShaderNodeMapRange")
    alt.inputs["From Min"].default_value = 0.1; alt.inputs["From Max"].default_value = 1.1; alt.inputs["To Min"].default_value = 1; alt.inputs["To Max"].default_value = 0
    mul = nt_.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    L2 = nt_.links.new
    L2(tc2.outputs["Object"], mp2.inputs["Vector"]); L2(mp2.outputs["Vector"], nz_.inputs["Vector"]); L2(nz_.outputs["Fac"], mr2.inputs["Value"])
    L2(tc2.outputs["Object"], sep2.inputs[0]); L2(sep2.outputs["Z"], alt.inputs["Value"])
    L2(mr2.outputs["Result"], mul.inputs[0]); L2(alt.outputs["Result"], mul.inputs[1]); L2(mul.outputs[0], vol.inputs["Density"])
    L2(vol.outputs["Volume"], nt_.nodes["Material Output"].inputs["Volume"])
    mp2.inputs["Location"].default_value[0] = 0; mp2.inputs["Location"].keyframe_insert("default_value", frame=1)
    mp2.inputs["Location"].default_value[0] = 0.25 * N / FPS; mp2.inputs["Location"].keyframe_insert("default_value", frame=N)
    o.data.materials.append(mt)


POPUP = next((x.get("popups") for x in MODELOS if x["uid"] == A.uid), None)
ZONA = next((x.get("luces_zona") for x in MODELOS if x["uid"] == A.uid), None)
if ZONA:   # modelos sin bombillas (AE86): el reflector detrás de la mica brilla blanco adelante (+X) y rojo atrás
    for _m in bpy.data.materials:
        if _m.name.split(".")[0] != ZONA["material"] or not _m.use_nodes:
            continue
        _p = next((n for n in _m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not _p:
            continue
        nt_ = _m.node_tree; Lk = nt_.links.new
        geo = nt_.nodes.new("ShaderNodeNewGeometry"); sx = nt_.nodes.new("ShaderNodeSeparateXYZ"); Lk(geo.outputs["Position"], sx.inputs[0])
        fr = nt_.nodes.new("ShaderNodeMath"); fr.operation = "GREATER_THAN"; fr.inputs[1].default_value = 0.0; Lk(sx.outputs["X"], fr.inputs[0])
        col = nt_.nodes.new("ShaderNodeMix"); col.data_type = "RGBA"
        col.inputs[6].default_value = (1.0, 0.02, 0.01, 1); col.inputs[7].default_value = (1.0, 0.95, 0.88, 1)   # atrás rojo, adelante blanco cálido
        Lk(fr.outputs[0], col.inputs[0]); Lk(col.outputs[2], _p.inputs["Emission Color"])
        fz = nt_.nodes.new("ShaderNodeMapRange"); fz.inputs["To Min"].default_value = ZONA.get("atras", 4.0); fz.inputs["To Max"].default_value = ZONA.get("frente", 6.0)
        Lk(fr.outputs[0], fz.inputs["Value"])
        # solo a la altura de faros/calaveras: las direccionales de la defensa (más abajo) quedan apagadas
        alto = nt_.nodes.new("ShaderNodeMath"); alto.operation = "GREATER_THAN"; alto.inputs[1].default_value = ZONA.get("z_min", 0.6)
        Lk(sx.outputs["Z"], alto.inputs[0])
        zg = nt_.nodes.new("ShaderNodeMath"); zg.operation = "MULTIPLY"; Lk(fz.outputs["Result"], zg.inputs[0]); Lk(alto.outputs[0], zg.inputs[1])
        mul = nt_.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 1.0
        Lk(zg.outputs[0], mul.inputs[0]); Lk(mul.outputs[0], _p.inputs["Emission Strength"])
        LUCES.append((mul.inputs[1], 1.0))
        print("LUCES POR ZONA en", _m.name)


def animar_popups(modo):
    """faros pop-up (AE86, RX-7, NSX, Miata NA): las piezas del faro giran sobre su bisagra trasera"""
    if not POPUP:
        return
    piezas = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(POPUP["prefijo"])]
    if not piezas:
        print("POPUPS: no encontré piezas", POPUP["prefijo"]); return
    a, b = bbox(piezas)
    piv = empty("Bisagra", parent=car)
    piv.matrix_world = Matrix.Translation(Vector((a.x, 0, b.z)))   # bisagra: arriba y atrás de la pieza
    bpy.context.view_layer.update()
    for o in piezas:
        _reparent(o, piv)
    cerrado = math.radians(POPUP.get("angulo", 45)) * POPUP.get("signo", 1)
    ini, fin = (cerrado, 0.0) if modo == "sube" else (0.0, cerrado)
    piv.rotation_euler.y = ini; piv.keyframe_insert("rotation_euler", frame=1)
    piv.rotation_euler.y = fin; piv.keyframe_insert("rotation_euler", frame=min(N, 14))
    print("POPUPS", modo, len(piezas))


# ------------------------------------------------------------------ cámara y tomas
cd = bpy.data.cameras.new("Cam"); cam = link(bpy.data.objects.new("Cam", cd)); sc.camera = cam
cd.sensor_width = 36
cd.dof.use_dof = True
mira = empty("Mira", (0, 0, H * 0.45))
cd.dof.focus_object = mira
tt = cam.constraints.new("TRACK_TO"); tt.target = mira; tt.track_axis = "TRACK_NEGATIVE_Z"; tt.up_axis = "UP_Y"

# puntos clave del coche (frente en +X, lado derecho en -Y)
F, B, Y, Z = mx.x, mn.x, W / 2, H
FARO = (F - 0.35, -Y * 0.72, Z * 0.48)
_heads = [o for o in meshes(objs) if any(k in o.name.lower() for k in ("headl", "head_l", "headlight", "faro"))]
if _heads:
    _a, _b = bbox(_heads)
    FARO = (_b.x - 0.15, -Y * 0.7, (_a.z + _b.z) / 2)
CALAVERA = (B + 0.25, -Y * 0.72, Z * 0.58)
RUEDA = (F - L * 0.2, -Y, Z * 0.27)
if ESC == "estudio" and SHOT["name"] in ("rueda", "rueda_lenta", "rueda_gira"):
    # 24-dic-2026: la tira de ese lado queda atrás del coche y la rueda delantera (rin negro) salía negra: Camaro x3, Silvia.
    # Softbox propio, arriba y del lado de la cámara: dibuja el borde de los rayos, el labio y las letras de la llanta.
    if SHOT.get("lado") == "der":
        softbox("RellenoRueda", (RUEDA[0] + 0.5, Y + 1.9, 1.7), 1.5, 0.8, 150, (RUEDA[0], Y, RUEDA[2]))
    else:
        # 30-dic-2026: la rueda del lado -Y (toma "rueda" sin lado) seguía NEGRA (GT-R Aimgain, frames 84-89) con el relleno de 150:
        # el rin negro glossy solo se ve por reflejos y la del lado +Y (lado der, sí se ve) la dibuja TiraIzq (adelante, 420).
        # Espejo de TiraIzq en -Y = misma luz que la rueda que sí sale bien.
        softbox("RellenoRueda", (L * 0.55, -W * 2.2, 1.6), 0.5, 3.2, 420, (0, 0, 0.7))


def lerp(a, b, k):
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


def toma(c0, c1, m0, m1, lens=(85, 85), f=2.8, ease=True):
    k = TOMA_FX                  # mov>1 = recorrido más largo en el mismo tiempo = cámara más rápida
    dentro = lambda p: B - 0.35 < p[0] < F + 0.35 and abs(p[1]) < Y + 0.35 and p[2] < H + 0.35
    while k > 1.0 and dentro(lerp(c0, c1, k)):   # nunca meter la cámara dentro del coche (sale negro)
        k -= 0.05
    c1 = lerp(c0, c1, k)
    if SHOT.get("lado") == "der":   # la misma toma desde el otro costado del coche (otro ángulo)
        c0, c1, m0, m1 = [(v[0], -v[1], v[2]) for v in (c0, c1, m0, m1)]
    if SHOT.get("invertir"):     # misma toma en sentido contrario (variar dirección / loop que regresa al frame 0)
        c0, c1, m0, m1, lens = c1, c0, m1, m0, (lens[1], lens[0])
    if ESC == "exterior" and t in ABIERTAS_EXT:   # la cámara a la altura de la foto del HDRI (si no, el coche "flota")
        c0 = (c0[0], c0[1], max(c0[2], 1.1)); c1 = (c1[0], c1[1], max(c1[2], 1.1))
    dz = PLAN.get("mira_dz", 0.0)   # mover el punto de mira (p.ej. banner: el coche sube en el cuadro sin estirar nada)
    m0 = (m0[0], m0[1], m0[2] + dz); m1 = (m1[0], m1[1], m1[2] + dz)
    # 6-dic-2026 "los coches se deslizan como en hielo": un travelling de lado con el coche quieto y las ruedas sin girar se lee
    # como coche patinando. En exterior además el piso del HDRI está en el infinito y no se mueve con la cámara.
    #  - exterior: la cámara NO se traslada (solo paneo + zoom): coche y piso del HDRI se mueven igual
    #  - estudio: la cámara gira en ARCO alrededor del coche (se lee como cámara orbitando, no como coche moviéndose)
    camino = None
    if ESC == "exterior":
        # cámara fija pero con movimiento visible (antes salía >25% de frames quietos): paneo de al menos 0.7 m en el
        # punto de mira (perpendicular a la vista) y zoom 1.3x
        vx, vy = m0[0] - c0[0], m0[1] - c0[1]; nv = math.hypot(vx, vy) or 1.0
        px, py = -vy / nv, vx / nv
        dm = math.hypot(m1[0] - m0[0], m1[1] - m0[1])
        if dm < 0.7:
            sgn = -1 if SHOT.get("invertir") else 1
            m1 = (m0[0] + sgn * px * 0.7, m0[1] + sgn * py * 0.7, m1[2])
        c1 = c0; lens = (lens[0], max(lens[1], lens[0]) * 1.3)
    else:
        cc = ((m0[0] + m1[0]) / 2, (m0[1] + m1[1]) / 2)
        def pol(c):
            return math.hypot(c[0] - cc[0], c[1] - cc[1]), math.atan2(c[1] - cc[1], c[0] - cc[0]), c[2]
        r0, a0, z0 = pol(c0); r1, a1, z1 = pol(c1)
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        camino = []
        for j in range(13):
            u = j / 12; e = u * u * (3 - 2 * u)           # ease in/out sobre el arco
            r_, a_, z_ = r0 + (r1 - r0) * e, a0 + da * e, z0 + (z1 - z0) * e
            camino.append((cc[0] + r_ * math.cos(a_), cc[1] + r_ * math.sin(a_), z_))
        if any(dentro(q) for q in camino):
            camino = None                                  # el arco tocaría el coche: recta normal
    if camino:
        for j, q in enumerate(camino):
            cam.location = q; cam.keyframe_insert("location", frame=1 + round((N - 1) * j / 12))
    for fr, cl, ml in ((1, c0, m0), (N, c1, m1)):
        if not camino:
            cam.location = cl; cam.keyframe_insert("location", frame=fr)
        mira.location = ml; mira.keyframe_insert("location", frame=fr)
    lm = PLAN.get("lente_mult", 1.0)   # <1 = más abierto (p.ej. banner con el coche chico y el piso desvaneciéndose)
    cd.lens = lens[0] * lm; cd.keyframe_insert("lens", frame=1)
    cd.lens = lens[1] * lm; cd.keyframe_insert("lens", frame=N)
    cd.dof.aperture_fstop = f
    for ob in (cam, mira, cd):
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR" if (camino and ob is cam) else ("BEZIER" if ease else "LINEAR")   # el arco ya trae su ease
                kp.easing = "EASE_IN_OUT"


def sacudida(amp):
    """cámara en mano: ruido suave en la posición (amp en metros)"""
    if amp <= 0:
        return
    for i in range(3):
        fc = cam.animation_data.action.fcurves.find("location", index=i)
        m = fc.modifiers.new("NOISE"); m.scale = 9 + 3 * i; m.strength = amp * (0.6 if i == 2 else 1); m.phase = 7 * i + A.shot * 3


ABIERTAS_EXT = ("reveal34", "frente34", "perfil", "trasera", "frente", "orbita90", "barrido")


def orbita(r, z, a0, a1, mira_, lens, f):
    """recorrido circular alrededor del coche (de a0 a a1 grados), con keyframes intermedios"""
    if SHOT.get("invertir"):
        a0, a1 = a1, a0
    if ESC == "exterior":   # en locación la cámara no se traslada (el piso del HDRI no se mueve): paneo corto + zoom
        z = max(z, 1.1); a = math.radians((a0 + a1) / 2)
        cam.location = (math.cos(a) * r, math.sin(a) * r, z); cam.keyframe_insert("location", frame=1)
        mira.location = mira_; mira.keyframe_insert("location", frame=1)
        mira.location = (mira_[0] + math.sin(a) * 0.6, mira_[1] - math.cos(a) * 0.6, mira_[2]); mira.keyframe_insert("location", frame=N)
        cd.lens = lens; cd.keyframe_insert("lens", frame=1); cd.lens = lens * 1.3; cd.keyframe_insert("lens", frame=N)
        cd.dof.aperture_fstop = f
        return
    k = 6
    for j in range(k + 1):
        a = math.radians(a0 + (a1 - a0) * TOMA_FX * j / k)
        cam.location = (math.cos(a) * r, math.sin(a) * r, z); cam.keyframe_insert("location", frame=1 + round((N - 1) * j / k))
    mira.location = mira_; mira.keyframe_insert("location", frame=1)
    cd.lens = lens; cd.dof.aperture_fstop = f


t = SHOT["name"]
VEL = SHOT.get("vel", 22.0)
manejo = t.startswith("manejo") or t == "rueda_gira"
ruedas_reales()
# 30-dic-2026 (Audi RS5 LB): el barril del rin es parte de la malla de la CARROCERÍA con el material de pintura -> se veía como
# cilindro naranja mate. "barril_pintura": {"color", "metal", "rough"} pasa a un metal las caras de pintura que quedan DENTRO del
# cilindro de cada rueda (radio 0.93 R, ancho de la llanta). Cilindros por cuadrante con los vértices de RUEDAS (un objeto puede tener 2 ruedas).
_BP = OVR.get("barril_pintura")
# 30-dic-2026: el Audi no trae ruedas separadas (RUEDAS = [], "LLANTA: el modelo no tiene llantas separadas") y el bloque no hacía
# NADA (sin línea BARRIL en el log). Sin RUEDAS, los puntos de las ruedas salen de las caras con los materiales "mats_rueda".
_bp_fuente = list(RUEDAS)
if _BP and not _bp_fuente:
    _bp_mr = set(_BP.get("mats_rueda", []))
    _bp_fuente = [o for o in meshes(objs) if any(sl.material and sl.material.name in _bp_mr for sl in o.material_slots)]
    if not _bp_fuente:
        print("BARRIL sin RUEDAS ni mats_rueda (", sorted(_bp_mr), "): no se aplica")
if _BP and _bp_fuente:
    import numpy as _bp_np
    _bp_pts = []
    for _bp_o in _bp_fuente:
        _bp_M = _bp_np.array(_bp_o.matrix_world)
        if _bp_o in RUEDAS:
            _bp_n = len(_bp_o.data.vertices); _bp_a = _bp_np.empty(_bp_n * 3); _bp_o.data.vertices.foreach_get("co", _bp_a)
            _bp_pts.append(_bp_a.reshape(-1, 3) @ _bp_M[:3, :3].T + _bp_M[:3, 3])
        else:   # solo las caras con material de rueda (el objeto puede ser la carrocería entera)
            _bp_k = [i for i, sl in enumerate(_bp_o.material_slots) if sl.material and sl.material.name in _bp_mr]
            _bp_np2 = len(_bp_o.data.polygons)
            _bp_a = _bp_np.empty(_bp_np2 * 3); _bp_o.data.polygons.foreach_get("center", _bp_a)
            _bp_m2 = _bp_np.empty(_bp_np2, dtype=_bp_np.int32); _bp_o.data.polygons.foreach_get("material_index", _bp_m2)
            _bp_pts.append(_bp_a.reshape(-1, 3)[_bp_np.isin(_bp_m2, _bp_k)] @ _bp_M[:3, :3].T + _bp_M[:3, 3])
    _bp_pts = _bp_np.concatenate(_bp_pts)
    _bp_cx = float(_bp_np.median(_bp_pts[:, 0]))
    _bp_cil = []
    for _bp_sx in (-1, 1):
        for _bp_sy in (-1, 1):
            _bp_q = _bp_pts[((_bp_pts[:, 0] - _bp_cx) * _bp_sx > 0) & (_bp_pts[:, 1] * _bp_sy > 0)]
            if len(_bp_q) < 30:
                continue
            _bp_lo, _bp_hi = _bp_np.percentile(_bp_q, 0.5, axis=0), _bp_np.percentile(_bp_q, 99.5, axis=0)
            _bp_cil.append(((_bp_lo + _bp_hi) / 2, (_bp_hi[2] - _bp_lo[2]) / 2, (_bp_hi[1] - _bp_lo[1]) / 2))
    _bp_mat = bpy.data.materials.new("Barril_rin"); _bp_mat.use_nodes = True
    color_fijo(bsdf(_bp_mat), _BP.get("color", (0.75, 0.75, 0.77)), _BP.get("metal", 1.0), _BP.get("rough", 0.12))
    _bp_tot = 0
    for _bp_o in meshes(objs):
        _bp_slots = [i for i, sl in enumerate(_bp_o.material_slots) if sl.material and sl.material.name in pintura]
        if not _bp_slots or not _bp_o.data.polygons:
            continue
        _bp_np_ = len(_bp_o.data.polygons)
        _bp_c = _bp_np.empty(_bp_np_ * 3); _bp_o.data.polygons.foreach_get("center", _bp_c)
        _bp_M = _bp_np.array(_bp_o.matrix_world); _bp_c = _bp_c.reshape(-1, 3) @ _bp_M[:3, :3].T + _bp_M[:3, 3]
        _bp_mi = _bp_np.empty(_bp_np_, dtype=_bp_np.int32); _bp_o.data.polygons.foreach_get("material_index", _bp_mi)
        _bp_sel = _bp_np.zeros(_bp_np_, dtype=bool)
        for _bp_cc, _bp_R, _bp_hw in _bp_cil:
            _bp_sel |= (((_bp_c[:, 0] - _bp_cc[0]) ** 2 + (_bp_c[:, 2] - _bp_cc[2]) ** 2) < (0.93 * _bp_R) ** 2) & (_bp_np.abs(_bp_c[:, 1] - _bp_cc[1]) < _bp_hw + 0.02)
        _bp_sel &= _bp_np.isin(_bp_mi, _bp_slots)
        if _bp_sel.any():
            _bp_o.data.materials.append(_bp_mat)
            _bp_mi[_bp_sel] = len(_bp_o.data.materials) - 1
            _bp_o.data.polygons.foreach_set("material_index", _bp_mi); _bp_o.data.update()
            _bp_tot += int(_bp_sel.sum())
    print("BARRIL pintura -> metal:", _bp_tot, "caras |", len(_bp_cil), "ruedas", [(tuple(_bp_np.round(c, 2)), round(float(r), 2)) for c, r, _ in _bp_cil])
RPS = SHOT.get("rueda_rps", 0.0)
if RPS:
    girar_lento(RPS)            # 0.3-0.5 vueltas/s y SIN motion blur en las ruedas
else:
    dirigir_ruedas(PLAN.get("direccion", -16))
sin_blur_ruedas()
if os.environ.get("DIAG_LLANTAS"):
    # diagnóstico: todo lo visible cerca de cada rueda (para encontrar llantas duplicadas/encimadas)
    bpy.context.view_layer.update()
    for i, ru in enumerate(RUEDAS):
        c = sum(bbox([ru]), Vector()) / 2
        print("DIAG rueda", i, ru.name, "centro", tuple(round(v, 3) for v in c))
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        a_, b_ = bbox([o]); c = (a_ + b_) / 2
        # 31-dic-2026: también piezas que CRUZAN la rueda aunque su centro esté lejos (rines de 2 ruedas en un objeto: Anglia)
        _dg_cruza = any(all(a_[k] < bbox([ru])[1][k] and b_[k] > bbox([ru])[0][k] for k in range(3)) and (b_ - a_).length < 4.5 for ru in RUEDAS)
        if _dg_cruza or any((c - sum(bbox([ru]), Vector()) / 2).length < 0.45 for ru in RUEDAS):
            print("DIAG obj", o.name, "| mats", [s.material.name for s in o.material_slots if s.material],
                  "| min", tuple(round(v, 3) for v in a_), "max", tuple(round(v, 3) for v in b_),
                  "| en RUEDAS", o in RUEDAS, "| en _ll", o in _ll, "| padre", o.parent.name if o.parent else None)
animar_luces(SHOT.get("luces", "on"))
if SHOT.get("barrido_luz"):
    barrido_luz()
if SHOT.get("niebla"):
    niebla()
if t == "popup" or (t in ("faro_on",) and SHOT.get("luces") in ("enciende", "apaga") and POPUP):
    animar_popups("sube" if SHOT.get("luces") != "apaga" else "baja")
if t == "trasera":        # 3/4 trasero bajo, sube, calaveras encendidas
    toma((B - 3.2, -Y - 2.6, 0.45), (B - 2.8, -Y - 2.2, 1.1), (B + 0.4, -Y * 0.4, 0.6), (B + 0.5, -Y * 0.3, 0.75), (55, 60), 3.5)
elif t == "faro":         # detalle del faro, deslizamiento
    toma((F + 1.5, -Y - 0.9, FARO[2] + 0.05), (F + 1.1, -Y - 1.4, FARO[2] + 0.12), FARO, (FARO[0] - 0.05, FARO[1], FARO[2]), (100, 100), 2.8)
elif t == "frente34":     # 3/4 frontal desde arriba, empuje
    toma((F + 3.8, -Y - 3.4, 2.4), (F + 3.0, -Y - 2.6, 2.0), (L * 0.15, 0, 0.6), (L * 0.18, 0, 0.6), (50, 55), 4)
elif t == "perfil":       # perfil lateral bajo, dolly a lo largo
    toma((F - 0.3, -Y - 4.6, 0.55), (B + 0.6, -Y - 4.6, 0.6), (F - 1.2, 0, 0.55), (B + 1.2, 0, 0.6), (70, 70), 3.5)
elif t == "rueda":        # rin delantero, arco
    toma((RUEDA[0] + 1.4, -Y - 1.3, 0.35), (RUEDA[0] - 0.3, -Y - 1.6, 0.5), RUEDA, RUEDA, (85, 85), 2.8)
elif t == "calavera":     # detalle de calavera
    toma((B - 1.2, -Y - 1.0, CALAVERA[2] + 0.1), (B - 1.4, -Y - 0.4, CALAVERA[2] + 0.05), CALAVERA, CALAVERA, (100, 100), 2.8)
elif t == "cenital":      # desde arriba girando
    toma((0.4, -0.6, H + 6.5), (-0.4, 0.6, H + 6.0), (0, 0, 0.3), (0, 0, 0.3), (40, 45), 5.6)
elif t == "frente":       # de frente, bajo, faros encendidos
    toma((F + 4.0, 0.6, 0.5), (F + 3.4, -0.5, 0.6), (F - 0.5, 0, 0.55), (F - 0.5, 0, 0.6), (70, 75), 3.5)
elif t == "barrido":      # órbita rápida de 3/4 frontal a perfil (transición con movimiento)
    orbita(L * 1.05, 0.7, -35, -100, (0, 0, 0.6), 35, 4)
elif t == "empuje":       # empuje rápido hacia el frente (golpe)
    toma((F + 6.0, -Y - 2.0, 0.6), (F + 2.2, -Y - 0.9, 0.55), (F - 0.6, 0, 0.55), (F - 0.6, 0, 0.55), (45, 60), 3.5, ease=False)
elif t == "abre":         # plano general que se abre (inicio/cierre en loop)
    toma((F + 2.0, -Y - 1.6, 0.5), (F + 5.5, -Y - 5.0, 1.6), (0.3, 0, 0.6), (0, 0, 0.6), (35, 32), 5.6)
elif t == "manejo_lado":  # lado bajo, "manejando": ruedas giran y los reflejos corren
    toma((RUEDA[0] + 1.0, -Y - 2.5, 0.42), (RUEDA[0] + 0.1, -Y - 2.3, 0.48), (RUEDA[0] - 0.4, 0, 0.45), (RUEDA[0] - 0.6, 0, 0.48), (35, 37), 3.5)
elif t == "manejo_frente":  # frente bajo "manejando"
    toma((F + 3.2, -Y - 1.2, 0.35), (F + 2.8, -Y - 0.6, 0.4), (F - 0.8, 0, 0.5), (F - 0.8, 0, 0.5), (32, 35), 3.5)
elif t in ("faro_on", "popup"):   # gancho: faro de cerca encendiéndose + push-in
    toma((F + 1.6, -Y - 1.1, FARO[2] + 0.1), (F + 0.95, -Y - 0.75, FARO[2] + 0.06), FARO, FARO, (70, 85), 2.8)
elif t == "calavera_on":  # gancho: calavera encendiéndose + push-in
    toma((B - 1.5, -Y - 1.1, CALAVERA[2] + 0.12), (B - 0.95, -Y - 0.7, CALAVERA[2] + 0.06), CALAVERA, CALAVERA, (70, 85), 2.8)
elif t == "rueda_lenta":  # gancho: rin girando lento + push-in
    toma((RUEDA[0] + 1.5, -Y - 1.3, 0.38), (RUEDA[0] + 0.7, -Y - 0.95, 0.34), RUEDA, RUEDA, (60, 75), 2.8)
elif t == "emblema":      # emblema/nariz del coche, deslizamiento corto
    NAR = (F - 0.02, 0.0, Z * 0.36)   # nariz/emblema a la altura de la defensa (se lee el nombre)
    toma((F + 1.9, -0.55, NAR[2] + 0.05), (F + 1.5, 0.35, NAR[2] + 0.02), NAR, NAR, (70, 75), 4.0)
elif t == "linea":        # línea de la carrocería: barrido cercano a lo largo del costado
    toma((F - 0.2, -Y - 1.9, Z * 0.6), (B + 1.6, -Y - 1.7, Z * 0.64), (F - 1.6, -Y, Z * 0.5), (B + 0.9, -Y, Z * 0.52), (50, 50), 5.6)
elif t == "reveal34":     # EL DROP: coche completo 3/4 frontal bajo, push-in con arco (la mejor toma)
    toma((F + 2.3, -Y - 1.85, 0.42), (F + 1.6, -Y - 1.15, 0.47), (0.7, 0, 0.58), (0.8, 0, 0.58), (30, 34), 4)
elif t == "orbita90":     # órbita de 90° de 3/4 frontal a 3/4 trasero
    orbita(L * 1.15, 0.65, -40, -130, (0, 0, 0.6), 30, 4)
elif t == "cenital_gira": # cenital girando 60°
    orbita(0.9, H + 6.2, -90, -30, (0, 0, 0.3), 38, 5.6)
elif t == "rueda_gira":   # rin girando de cerca
    toma((RUEDA[0] + 0.9, -Y - 1.4, 0.3), (RUEDA[0] + 0.2, -Y - 1.5, 0.35), RUEDA, RUEDA, (70, 75), 2.8)
else:                     # hero 3/4 frontal (still de revisión de modelo)
    toma((F + 3.4, -Y - 3.0, 1.1), (F + 3.3, -Y - 3.0, 1.1), (0.2, 0, 0.62), (0.2, 0, 0.62), (60, 60), 4)
sacudida(SHOT.get("sacudida", 0.0))
# profundidad de campo de foto real
FM = PLAN.get("fstop_mult", 0.75)
if t in ("faro", "rueda", "rueda_gira", "faro_on", "rueda_lenta", "popup"):
    cd.dof.aperture_fstop = max(1.4, cd.dof.aperture_fstop * 0.7)
elif t in ("calavera", "calavera_on", "emblema", "linea"):   # detalle que debe leerse: foco más profundo
    cd.dof.aperture_fstop = max(2.8, cd.dof.aperture_fstop)
else:
    foco = empty("Foco", (FARO[0], FARO[1] - 0.1, FARO[2]) if t not in ("trasera",) else (B + 0.5, -Y * 0.95, 0.6))
    if t in ("perfil", "manejo_lado"):
        foco.location = (0, -Y, 0.55)
    cd.dof.focus_object = foco
    cd.dof.aperture_fstop = max(1.4, cd.dof.aperture_fstop * FM)
print("DOF f/", round(cd.dof.aperture_fstop, 1))

# ------------------------------------------------------------------ render
r = sc.render
r.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = A.samples
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.015
sc.cycles.use_denoising = True
sc.cycles.denoiser = "OPENIMAGEDENOISE"
sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"   # el denoiser usa albedo y normales: no embarra el detalle
try:
    sc.cycles.denoising_prefilter = "ACCURATE"; sc.cycles.denoising_quality = "HIGH"
except Exception:
    pass
sc.cycles.max_bounces = 8; sc.cycles.glossy_bounces = 4; sc.cycles.transmission_bounces = 8
sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
sc.cycles.blur_glossy = 0.5
r.use_persistent_data = True
r.use_motion_blur = not SHOT.get("rueda_rps"); r.motion_blur_shutter = 0.2   # con ruedas girando: sin blur (ghosting de rayos)
r.resolution_x, r.resolution_y, r.resolution_percentage = *PLAN.get("res", (1080, 1920)), int(100 * PLAN.get("superres", 1))
if A.tira:   # franja horizontal k de n (Blender mide el borde desde abajo)
    k_, n_ = (int(x) for x in A.tira.split("/"))
    r.use_border = True; r.use_crop_to_border = True
    r.border_min_x, r.border_max_x = 0.0, 1.0
    r.border_min_y, r.border_max_y = 1 - (k_ + 1) / n_, 1 - k_ / n_
vs = sc.view_settings
vs.view_transform = "AgX"
for look in (("AgX - Punchy", "Punchy") if PLAN.get("livery") else ()) + ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Base Contrast"):
    try:
        vs.look = look
        break
    except TypeError:
        pass
vs.exposure = SHOT.get("exposure", PLAN.get("exposure", 0.0))   # antes -0.5: los edits salían oscuros (38-45/255)

os.makedirs(A.out, exist_ok=True)
if A.still:
    sc.frame_set(max(1, N // 2))
    r.image_settings.file_format = "JPEG"; r.image_settings.quality = 97
    r.filepath = os.path.join(A.out, f"still_{PLAN.get('id', 'x')}_{A.shot:02d}_{t}" + (f"_tira{A.tira.split('/')[0]:0>2}" if A.tira else "") + ".jpg")
    if A.tira:
        r.image_settings.file_format = "PNG"; r.image_settings.color_depth = "16"; r.filepath = r.filepath[:-4] + ".png"
    bpy.ops.render.render(write_still=True)
else:
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"; r.ffmpeg.codec = "H264"
    r.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"; r.ffmpeg.ffmpeg_preset = "GOOD"
    if A.rango:
        a, b = (int(x) for x in A.rango.split("-"))
        sc.frame_start, sc.frame_end = a, min(b, N)
    r.filepath = os.path.join(A.out, f"toma_{A.shot:02d}_")
    bpy.ops.render.render(animation=True)
print("LISTO", t, N)
