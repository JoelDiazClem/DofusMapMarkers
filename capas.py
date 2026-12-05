"""Genera cache/capas.json (posiciones de recursos, pesca y marcadores del mapamundi) y cache/iconos_juego/
desde el juego instalado. Se regenera solo cuando cambian los catalogos del juego (ver docs/diseno-capas.md)."""
import hashlib
import os
from collections import Counter, defaultdict

import comun as C

FORMATO = 2   # sube cuando cambia la forma de capas.json
HASHED = ("Map/Data", "Data", "Picto/Items")
SURFACE = 1   # mapamundi donde se pintan los mapas sin mapamundi (minas)


def _paths(root):
    cache = C.project_paths(root)["cache"]
    return os.path.join(cache, "capas.json"), os.path.join(cache, "iconos_juego")


def firma(content):
    """Contenido de los catalog_1.0.hash de las carpetas que se leen, hash de los textos y version de formato."""
    sig = {"formato": FORMATO}
    for folder in HASHED:
        with open(os.path.join(content, *folder.split("/"), "catalog_1.0.hash"), encoding="utf-8") as f:
            sig[folder] = f.read().strip()
    with open(os.path.join(content, "I18n", "es.bin"), "rb") as f:   # los textos no tienen catalogo
        sig["I18n/es.bin"] = hashlib.sha1(f.read()).hexdigest()
    with open(os.path.join(content, "..", "aa", "catalog.hash"), encoding="utf-8") as f:   # iconos de marcadores
        sig["aa"] = f.read().strip()
    return sig


def _positions(points):
    """{(mapamundi, x, y): bajo_tierra} -> {"<mapamundi>": [[x, y] o [x, y, 1]]}; la superficie manda."""
    out = defaultdict(list)
    for (wm, x, y), under in sorted(points.items(), key=lambda kv: (kv[0][0], kv[0][2], kv[0][1])):
        out[str(wm)].append([x, y, 1] if under else [x, y])
    return dict(out)


def _add(points, info):
    under = info["worldMap"] == -1
    key = (SURFACE if under else info["worldMap"], info["posX"], info["posY"])
    points[key] = points.get(key, True) and under


def construir(maps_info, interactives, assign, zone_gfx, jobs, items, job_of, hints, hint_cats, text, fish_job=None):
    """Contenido de capas.json a partir de los datos del juego ya leidos (sin firma).
    La zona de pesca reune todos los sitios de pesca, tambien aquellos cuyo pez se conoce."""
    res_points, zone_points = defaultdict(dict), {}
    for map_id, els in interactives.items():
        info = maps_info.get(map_id)
        if not info:
            continue
        for gfx, _cell in els:
            if gfx in assign:
                _add(res_points[assign[gfx][0]], info)
            if gfx in zone_gfx or assign.get(gfx, (None, None))[1] == "pez":
                _add(zone_points, info)

    confidence = {}
    for res, conf in assign.values():
        if conf != "variante":
            confidence[res] = "alta" if conf == "pez" else conf
    recursos = {}
    for res, points in res_points.items():
        item = items[res]
        recursos[str(res)] = {"nombre": text(item["nameId"]) or str(res), "icono": f"iconos_juego/{item['iconId']}.png",
                              "confianza": confidence.get(res, "alta"), "posiciones": _positions(points)}

    by_job = defaultdict(list)
    for res in res_points:
        by_job[job_of[res]].append(res)
    oficios = sorted(({"id": j["id"], "nombre": text(j["nameId"]) or str(j["id"]),
                       "recursos": sorted(by_job[j["id"]], key=lambda r: recursos[str(r)]["nombre"])}
                      for j in jobs if by_job.get(j["id"])), key=lambda o: o["nombre"])

    markers = defaultdict(lambda: defaultdict(list))
    for h in hints:
        markers[h["categoryId"]][str(h["worldMapId"])].append([h["x"], h["y"], text(h["nameId"]) or "", h.get("gfx")])
    categorias = []
    for c in sorted(hint_cats, key=lambda c: c["id"]):
        if not markers.get(c["id"]):
            continue
        gfx = Counter(p[3] for pts in markers[c["id"]].values() for p in pts if p[3] is not None)
        categorias.append({"id": c["id"], "nombre": text(c["nameId"]) or str(c["id"]),
                           # icono de la lista: el del juego mas usado en la categoria
                           "icono": f"iconos_juego/hint_{gfx.most_common(1)[0][0]}.png" if gfx else None,
                           "marcadores": {wm: pts for wm, pts in markers[c["id"]].items()}})
    return {"oficios": oficios, "recursos": recursos,
            "pesca": {"nombre": "Zona de pesca", "oficio": fish_job, "posiciones": _positions(zone_points)},
            "categorias": categorias}


def _drop_missing_hint_icons(data, found):
    """Los marcadores cuyo icono no esta en el juego se dibujan con la letra de su categoria."""
    for cat in data["categorias"]:
        for pts in cat["marcadores"].values():
            for p in pts:
                if p[3] not in found:
                    p[3] = None
        if cat["icono"] and int(cat["icono"].split("_")[-1].split(".")[0]) not in found:
            cat["icono"] = None


def _generar(root, content, log):
    import deduccion
    import juego
    log("Preparando las capas de recursos (solo la primera vez, tarda unos minutos)...")
    text = juego.load_texts(os.path.join(content, "I18n", "es.bin"))
    maps_info = {m["id"]: m for m in juego.data_refs(content, "mapsinformation")}
    skills = juego.data_refs(content, "skills")
    job_of = {s["gatheredRessourceItem"]: s["parentJobId"] for s in skills if s.get("gatheredRessourceItem", -1) > 0}
    items = {i["id"]: i for i in juego.data_refs(content, "items") if i.get("id") in job_of}
    res_subs = defaultdict(set)
    for sa in juego.data_refs(content, "subareas"):
        for r in set(sa.get("harvestables") or []) & set(items):
            res_subs[r].add(sa["id"])
    interactives = juego.map_interactives(content, log)
    gfx_subs = defaultdict(Counter)
    for map_id, els in interactives.items():
        info = maps_info.get(map_id)
        if info:
            for gfx, _cell in els:
                gfx_subs[gfx][info["subAreaId"]] += 1
    assign, zone, fish_job = deduccion.asignar(gfx_subs, res_subs, job_of)
    data = construir(maps_info, interactives, assign, zone, juego.data_refs(content, "jobs"), items, job_of,
                     juego.data_refs(content, "hints"), juego.data_refs(content, "hintcategories"), text, fish_job)
    icons_dir = _paths(root)[1]
    wanted = {items[int(r)]["iconId"] for r in data["recursos"]}
    missing = wanted - juego.extract_item_icons(content, wanted, icons_dir)
    if missing:
        log(f"  Aviso: no encuentro {len(missing)} iconos de recursos; esos recursos no se pintarán.")
    hint_gfx = {p[3] for c in data["categorias"] for pts in c["marcadores"].values() for p in pts if p[3] is not None}
    _drop_missing_hint_icons(data, juego.extract_hint_icons(content, hint_gfx, icons_dir))
    log(f"  {len(data['recursos'])} recursos y {len(data['categorias'])} categorías de marcadores listos.")
    return data


def ensure_capas(root=C.HERE, log=print):
    """capas.json al dia: lo regenera si falta, no se puede leer o el juego ha cambiado."""
    import juego
    path, icons_dir = _paths(root)
    content = juego.content_dir(C.load_config(root))
    sig = firma(content)
    try:
        data = C.read_json(path)
        icons_ok = all(os.path.exists(os.path.join(icons_dir, os.path.basename(r["icono"])))
                       for r in data["recursos"].values())
        if data.get("firma") == sig and icons_ok:
            return data
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    data = _generar(root, content, log)
    data["firma"] = sig
    os.makedirs(os.path.dirname(path), exist_ok=True)
    C.write_json_atomic(path, data)
    return data


if __name__ == "__main__":
    try:
        ensure_capas()
    except Exception as e:  # mensaje legible en vez de una traza
        print("No puedo preparar las capas:", C.mensaje_oserror(e) if isinstance(e, OSError) else f"{type(e).__name__}: {e}")
        raise SystemExit(1)
