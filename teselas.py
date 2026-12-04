"""Extrae una vez las imagenes del mapamundi (desde copia_original/) a cache/tiles/<mapa>/<zoom>/<n>.jpg
para que el editor pueda mostrarlas. Se regeneran solas si el juego se actualiza."""
import os, json, math, warnings
warnings.filterwarnings("ignore")

import UnityPy
from PIL import Image

import parchear as P

CACHE = os.path.join(P.HERE, "cache")
TILES = os.path.join(CACHE, "tiles")
VERSION = os.path.join(TILES, "version.json")
WORLDMAPS = os.path.join(CACHE, "worldmaps.json")


def _write_worldmaps(cfg, available):
    wms = P.load_worldmaps(P.game_paths(cfg)["worldmaps_data"])
    out = {}
    for wid, wm in sorted(wms.items()):
        if wid not in available:
            continue
        zooms = sorted(available[wid], key=float)
        out[str(wid)] = {
            "id": wid,
            "origineX": wm["origineX"], "origineY": wm["origineY"],
            "mapWidth": wm["mapWidth"], "mapHeight": wm["mapHeight"],
            "totalWidth": wm["totalWidth"], "totalHeight": wm["totalHeight"],
            "zooms": [{"zoom": z, "escala": float(z),
                       "cols": math.ceil(round(wm["totalWidth"] * float(z)) / P.TILE)} for z in zooms],
        }
    tmp = WORLDMAPS + ".tmp"
    json.dump(out, open(tmp, "w"), indent=1)
    os.replace(tmp, WORLDMAPS)


def ensure_tiles(log=print):
    """Devuelve la carpeta cache/tiles, extrayendo las teselas si faltan o estan desfasadas."""
    cfg = P.load_config()
    state = P.ensure_backup(cfg, log)
    sha = state["original_sha"]
    if os.path.exists(VERSION) and os.path.exists(WORLDMAPS):
        if json.load(open(VERSION)).get("original_sha") == sha:
            return TILES

    log("Extrayendo las imagenes del mapa (solo la primera vez, tarda unos minutos)...")
    b_bundle = os.path.join(P.BACKUP, "worldmap_assets_.bundle")
    cat = open(os.path.join(P.BACKUP, "catalog_1.0.bin"), "rb").read()
    index = P.build_index(cat)
    env = UnityPy.load(b_bundle)
    available = {}
    n = 0
    for guid, obj in env.container.items():
        path = index.get(guid)
        if not path or obj.type.name != "Texture2D":
            continue
        _, wid, zoom, name = path.split("/")
        dst = os.path.join(TILES, wid, zoom, name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        t = obj.read()
        sd = t.m_StreamData
        res = env.file.files[sd.path.split("/")[-1]]
        raw = bytes(res.bytes[sd.offset: sd.offset + sd.size])
        img = Image.frombytes("RGBA", (t.m_Width, t.m_Height), raw, "bcn", 7).transpose(Image.FLIP_TOP_BOTTOM)
        img.convert("RGB").save(dst, quality=88)
        available.setdefault(int(wid), set()).add(zoom)
        n += 1
        if n % 100 == 0:
            log(f"  {n} imagenes...")
    _write_worldmaps(cfg, available)
    json.dump({"original_sha": sha, "teselas": n}, open(VERSION, "w"))
    log(f"  {n} imagenes extraidas.")
    return TILES


if __name__ == "__main__":
    ensure_tiles()
