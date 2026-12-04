"""Extrae una vez las imagenes del mapamundi (desde copia_original/) a cache/tiles/<mapa>/<zoom>/<n>.jpg
para que el editor pueda mostrarlas. Se regeneran solas si el juego se actualiza."""
import os

import comun as C
import parchear as P

FORMATO = 3   # sube cuando cambia worldmaps.json; entonces se regenera solo ese archivo


def _cache_paths(root):
    cache = C.project_paths(root)["cache"]
    tiles = os.path.join(cache, "tiles")
    return tiles, os.path.join(tiles, "version.json"), os.path.join(cache, "worldmaps.json")


def _texts(cfg):
    import juego   # nombres de los mapamundis en el idioma del juego
    return juego.load_texts(os.path.join(juego.content_dir(cfg), "I18n", "es.bin"))


def _worldmaps_json(game, zooms, text):
    wms = P.load_worldmaps(game["worldmaps_data"])
    out = {}
    for wid in sorted(zooms):
        wm = wms.get(wid)
        if wm is None:
            continue
        out[str(wid)] = {
            "id": wid,
            "nombre": text(wm.get("nameId")) or f"Mapa {wid}",
            **{k: wm[k] for k in ("origineX", "origineY", "mapWidth", "mapHeight", "totalWidth", "totalHeight")},
            "zooms": [{"zoom": z, "escala": float(z), "cols": C.tile_count(wm["totalWidth"], float(z)),
                       "rows": C.tile_count(wm["totalHeight"], float(z))} for z in zooms[wid]],
        }
    return out


def ensure_tiles(root=C.HERE, log=print):
    """Devuelve la carpeta cache/tiles, extrayendo las teselas si faltan o estan desfasadas."""
    tiles_dir, version_path, wm_path = _cache_paths(root)
    cfg = C.load_config(root)
    sha = P.ensure_backup(root, cfg, log)["original_sha"]
    version = C.read_json(version_path) if os.path.exists(version_path) else {}
    if version.get("original_sha") == sha and os.path.exists(wm_path):
        if version.get("formato") != FORMATO:
            index = P.build_index(C.read_bytes(os.path.join(C.project_paths(root)["backup"], C.CATALOG_NAME)))
            C.write_json_atomic(wm_path, _worldmaps_json(C.game_paths(cfg), P.zooms_from_index(index), _texts(cfg)))
            C.write_json_atomic(version_path, {**version, "formato": FORMATO})
        return tiles_dir

    log("Extrayendo las imágenes del mapa (solo la primera vez, tarda unos minutos)...")
    backup = C.project_paths(root)["backup"]
    index = P.build_index(C.read_bytes(os.path.join(backup, C.CATALOG_NAME)))
    with P.WorldmapBundle(os.path.join(backup, C.BUNDLE_NAME), index) as bundle:
        total = len(bundle.tex)
        for n, path in enumerate(bundle.tex, 1):
            dst = os.path.join(tiles_dir, *path.split("/")[1:])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            bundle.decode(path)[1].convert("RGB").save(dst, quality=88)
            if n % 100 == 0:
                log(f"  {n} imágenes...")
    C.write_json_atomic(wm_path, _worldmaps_json(C.game_paths(cfg), P.zooms_from_index(index), _texts(cfg)))
    # version.json va al final: si se corta, la proxima vez se extrae de nuevo
    C.write_json_atomic(version_path, {"original_sha": sha, "teselas": total, "formato": FORMATO})
    log(f"  {total} imágenes extraídas.")
    return tiles_dir


if __name__ == "__main__":
    try:
        ensure_tiles()
    except (C.Aborto, ValueError, OSError) as e:
        print(C.mensaje_oserror(e) if isinstance(e, OSError) else e)
        raise SystemExit(1)
