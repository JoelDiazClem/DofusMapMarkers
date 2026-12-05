"""Lectura de los datos del juego instalado que necesitan las capas: textos, tablas de datos,
elementos interactivos de cada mapa e iconos de objetos."""
import gc
import os
import re
import struct
import warnings

import UnityPy
from UnityPy.exceptions import UnityVersionFallbackWarning

UnityPy.config.FALLBACK_UNITY_VERSION = "6000.3.16f1"
warnings.filterwarnings("ignore", category=UnityVersionFallbackWarning)

HEADER = 7   # bytes antes de la tabla de textos en I18n/<idioma>.bin


def content_dir(cfg):
    return os.path.join(cfg["carpeta_juego"], "Dofus_Data", "StreamingAssets", "Content")


def load_texts(path):
    """Funcion id -> texto de I18n/<idioma>.bin: tabla de pares (id u32, posicion u32) y textos UTF-8
    precedidos de su longitud en LEB128. La tabla acaba donde empieza el primer texto."""
    with open(path, "rb") as f:
        d = f.read()
    first = struct.unpack_from("<I", d, HEADER + 4)[0]
    table = dict(struct.iter_unpack("<II", d[HEADER:HEADER + (first - HEADER) // 8 * 8]))

    def text(i):
        off = table.get(i)
        if off is None or off >= len(d):
            return None
        length = shift = 0
        while True:
            b = d[off]
            off += 1
            length |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        return d[off:off + length].decode("utf-8", "replace")
    return text


def data_refs(content, name):
    """Filas de la tabla Data/data_assets_<name>dataroot.asset.bundle."""
    env = UnityPy.load(os.path.join(content, "Data", f"data_assets_{name}dataroot.asset.bundle"))
    for obj in env.objects:
        if obj.type.name == "MonoBehaviour":
            return [r["data"] for r in obj.read_typetree()["references"]["RefIds"] if r.get("data")]
    return []


def map_interactives(content, log=print):
    """{id de mapa: [(gfxId, cellId)]} de los elementos interactivos de todos los mapas."""
    folder = os.path.join(content, "Map", "Data")
    files = sorted(f for f in os.listdir(folder) if f.endswith(".bundle"))
    maps = {}
    for n, f in enumerate(files, 1):
        env = UnityPy.load(os.path.join(folder, f))
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            t = obj.read_typetree()
            if "cellsData" not in t:
                continue
            maps[t["id"]] = [(d.get("gfxId"), d.get("cellId"))
                             for d in (r.get("data") or {} for r in t.get("references", {}).get("RefIds", []))
                             if d.get("<interactiveId>k__BackingField")]
        env = None
        if n % 50 == 0:
            gc.collect()   # UnityPy no suelta los archivos hasta que el recolector pasa
            log(f"  {n}/{len(files)} archivos de mapas...")
    return maps


def extract_hint_icons(content, gfx_ids, out_dir):
    """Guarda hint_<gfx>.png (iconos de los marcadores del mapamundi) y devuelve los gfx que ha encontrado."""
    os.makedirs(out_dir, exist_ok=True)
    bundle = os.path.join(content, "..", "aa", "StandaloneWindows64", "uidarkstone_assets_all.bundle")
    env = UnityPy.load(bundle)
    found = set()
    for path, obj in env.container.items():
        m = re.search(r"/hints/(\d+)\.png$", path)
        if not m or obj.type.name not in ("Sprite", "Texture2D") or int(m.group(1)) not in gfx_ids:
            continue
        obj.read().image.save(os.path.join(out_dir, f"hint_{m.group(1)}.png"))
        found.add(int(m.group(1)))
    env = None
    gc.collect()
    return found


def extract_item_icons(content, icon_ids, out_dir):
    """Guarda <iconId>.png de cada icono pedido y devuelve los que ha encontrado."""
    os.makedirs(out_dir, exist_ok=True)
    env = UnityPy.load(os.path.join(content, "Picto", "Items", "item_assets_1x.bundle"))
    found = set()
    for path, obj in env.container.items():
        m = re.search(r"/items/1x/(\d+)\.png$", path)
        if not m or obj.type.name != "Texture2D" or int(m.group(1)) not in icon_ids:
            continue
        obj.read().image.save(os.path.join(out_dir, m.group(1) + ".png"))
        found.add(int(m.group(1)))
    env = None
    gc.collect()
    return found
