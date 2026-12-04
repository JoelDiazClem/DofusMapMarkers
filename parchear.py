"""Dibuja los iconos de iconos.json sobre las imagenes del mapamundi/minimapa de Dofus 3.

Uso:
  python parchear.py --vista-previa   genera PNGs en vista_previa/ sin tocar el juego
  python parchear.py                  parchea el juego (Dofus debe estar cerrado)
  python restaurar.py                 deja los archivos originales

Siempre parte de la copia original (copia_original/), asi que se puede ejecutar
tantas veces como se quiera: los iconos no se acumulan.
"""
import sys, os, re, json, math, struct, shutil, hashlib, subprocess, warnings
warnings.filterwarnings("ignore")

import UnityPy
from UnityPy.streams import EndianBinaryReader
from PIL import Image, ImageDraw, ImageFont, ImageColor
import etcpak

UnityPy.config.FALLBACK_UNITY_VERSION = "6000.3.16f1"

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "iconos.json")
BACKUP = os.path.join(HERE, "copia_original")
STATE = os.path.join(HERE, "estado.json")
PREVIEW = os.path.join(HERE, "vista_previa")
TILE = 1024


# ---------------------------------------------------------------- rutas del juego
def game_paths(cfg):
    root = cfg["carpeta_juego"]
    content = os.path.join(root, "Dofus_Data", "StreamingAssets", "Content")
    wm = os.path.join(content, "Picto", "Worldmaps")
    return {
        "bundle": os.path.join(wm, "worldmap_assets_.bundle"),
        "catalog": os.path.join(wm, "catalog_1.0.bin"),
        "worldmaps_data": os.path.join(content, "Data", "data_assets_worldmapsdataroot.asset.bundle"),
    }


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def load_state():
    return json.load(open(STATE)) if os.path.exists(STATE) else {}


def dofus_running():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dofus.exe"], capture_output=True, text=True).stdout
    return "Dofus.exe" in out


# ---------------------------------------------------------------- catalogo Addressables
def catalog_bundle_crc_offset(cat: bytes, bundle_size: int):
    """En las opciones del bundle, el CRC (u32) va justo antes del tamano del bundle."""
    pos = [m.start() for m in re.finditer(re.escape(struct.pack("<I", bundle_size)), cat)]
    if len(pos) != 1:
        raise RuntimeError(f"No encuentro el tamano del bundle en el catalogo ({len(pos)} coincidencias)")
    return pos[0] - 4


def build_index(cat: bytes):
    """GUID interno -> 'worldmaps/<id>/<zoom>/<n>.jpg'."""
    N = len(cat)
    u32 = lambda o: struct.unpack_from("<I", cat, o)[0]
    cache = {}

    def plain(i):
        if not (4 <= i < N):
            return None
        h = u32(i - 4)
        ln = h & 0x3FFFFFFF
        if h & 0x80000000 or not (1 <= ln <= 200) or i + ln > N:
            return None
        s = cat[i:i + ln]
        return s.decode() if all(0x20 <= c < 0x7F for c in s) else None

    def resolve(i):
        if i in cache:
            return cache[i]
        r = None
        if i & 0x40000000:  # cadena dinamica: nodos {parte, siguiente}, ultima parte primero
            node, parts = i & 0x3FFFFFFF, []
            while 0 <= node < N - 8 and len(parts) < 16:
                p = plain(u32(node))
                if p is None:
                    parts = None
                    break
                parts.append(p)
                nxt = u32(node + 4)
                if nxt == 0xFFFFFFFF:
                    break
                node = nxt
            if parts:
                r = "/".join(reversed(parts))
        else:
            r = plain(i)
        cache[i] = r
        return r

    idx = {}
    for o in range(0, N - 8):
        a, b = u32(o), u32(o + 4)
        if not (4 <= b < N and 4 <= (a & 0x3FFFFFFF) < N):
            continue
        sb = resolve(b)
        if not sb or len(sb) != 32 or not re.fullmatch(r"[0-9a-f]{32}", sb):
            continue
        sa = resolve(a)
        if sa and sa.startswith("worldmaps/") and sa.endswith(".jpg"):
            idx[sb] = sa
    return idx


# ---------------------------------------------------------------- datos de mapamundis
def load_worldmaps(path):
    env = UnityPy.load(path)
    out = {}
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        tree = obj.read_typetree()
        for ref in tree.get("references", {}).get("RefIds", []):
            d = ref.get("data", {})
            if "origineX" in d:
                out[int(d["id"])] = d
    return out


# ---------------------------------------------------------------- coordenadas y configuracion
STYLE_KEYS = ("forma", "color", "texto", "tamano", "imagen")


def cell_center_px(wm, x, y):
    """Centro de la casilla [x,y] en pixeles del mapamundi a zoom 1."""
    return (wm["origineX"] + (x + 0.5) * wm["mapWidth"],
            wm["origineY"] + (y + 0.5) * wm["mapHeight"])


def pixel_to_cell(wm, px, py):
    return (math.floor((px - wm["origineX"]) / wm["mapWidth"]),
            math.floor((py - wm["origineY"]) / wm["mapHeight"]))


def resolve_style(cfg, icon):
    """Estilo final de un icono: el de su tipo, con lo que el propio icono sobrescriba.
    None si el icono apunta a un tipo que ya no existe."""
    style = {}
    if "tipo" in icon:
        tipo = cfg.get("tipos", {}).get(icon["tipo"])
        if tipo is None:
            return None
        style.update(tipo)
    style.update({k: v for k, v in icon.items() if k in STYLE_KEYS})
    return style


def migrate_config(cfg):
    """Convierte iconos con estilo propio en tipos. Devuelve True si cambio algo."""
    changed = False
    if "tipos" not in cfg:
        cfg["tipos"] = {}
        changed = True
    tipos = cfg["tipos"]
    for icon in cfg.get("iconos", []):
        if "mapa" not in icon:
            icon["mapa"] = 1
            changed = True
        style = {k: icon.pop(k) for k in STYLE_KEYS if k in icon}
        nota = icon.pop("nota", None)
        if "tipo" in icon or not (style or nota):
            changed = changed or bool(style or nota)
            continue
        tid = next((k for k, t in tipos.items()
                    if {kk: vv for kk, vv in t.items() if kk != "nombre"} == style), None)
        if tid is None:
            n = 1
            while f"t{n}" in tipos:
                n += 1
            tid = f"t{n}"
            tipos[tid] = {"nombre": nota or f"Tipo {n}", **style}
        icon["tipo"] = tid
        changed = True
    return changed


def load_config():
    return json.load(open(CONFIG, encoding="utf-8"))


def write_json_atomic(path, obj):
    """Escribe en un temporal unico de la misma carpeta y lo mueve encima: nunca queda a medias."""
    import tempfile
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def save_config(cfg):
    write_json_atomic(CONFIG, cfg)


# ---------------------------------------------------------------- iconos
def font(size):
    for name in ("arialbd.ttf", "seguisb.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def star_points(cx, cy, r_out, r_in, n=5):
    pts = []
    for k in range(2 * n):
        r = r_out if k % 2 == 0 else r_in
        a = -math.pi / 2 + k * math.pi / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def render_icon(icon, size):
    """Devuelve una imagen RGBA cuadrada de lado `size` con el icono centrado."""
    if icon.get("imagen"):
        name = str(icon["imagen"])
        if os.path.basename(name) != name or name in (".", ".."):
            return None  # solo nombres de archivo dentro de imagenes/
        p = os.path.join(HERE, "imagenes", name)
        try:
            im = Image.open(p).convert("RGBA")
        except OSError:
            return None
        im.thumbnail((size, size), Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size))
        canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
        return canvas

    ss = 4  # supersampling para bordes suaves
    S = size * ss
    im = Image.new("RGBA", (S, S))
    d = ImageDraw.Draw(im)
    color = ImageColor.getrgb(icon.get("color", "#e8302a"))
    edge = (255, 255, 255, 255)
    shadow = (0, 0, 0, 110)
    c = S / 2
    r = S / 2 - 2 * ss
    forma = icon.get("forma", "circulo")
    sh = 1.5 * ss
    if forma == "estrella":
        d.polygon(star_points(c + sh, c + sh, r, r * 0.45), fill=shadow)
        d.polygon(star_points(c, c, r, r * 0.45), fill=edge)
        d.polygon(star_points(c, c, r - 2.2 * ss, (r - 2.2 * ss) * 0.45), fill=color)
    elif forma == "cuadrado":
        d.rounded_rectangle([c - r + sh, c - r + sh, c + r + sh, c + r + sh], radius=r * 0.3, fill=shadow)
        d.rounded_rectangle([c - r, c - r, c + r, c + r], radius=r * 0.3, fill=edge)
        q = r - 2 * ss
        d.rounded_rectangle([c - q, c - q, c + q, c + q], radius=q * 0.3, fill=color)
    elif forma == "rombo":
        dia = lambda k, o=0: [(c + o, c - k + o), (c + k + o, c + o), (c + o, c + k + o), (c - k + o, c + o)]
        d.polygon(dia(r, sh), fill=shadow)
        d.polygon(dia(r), fill=edge)
        d.polygon(dia(r - 2.8 * ss), fill=color)
    else:  # circulo
        d.ellipse([c - r + sh, c - r + sh, c + r + sh, c + r + sh], fill=shadow)
        d.ellipse([c - r, c - r, c + r, c + r], fill=edge)
        q = r - 2 * ss
        d.ellipse([c - q, c - q, c + q, c + q], fill=color)

    txt = icon.get("texto")
    if txt:
        f = font(int(S * (0.55 if len(txt) == 1 else 0.42)))
        lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
        tc = (20, 20, 20, 255) if lum > 170 else (255, 255, 255, 255)
        d.text((c, c + ss), txt, font=f, fill=tc, anchor="mm")
    return im.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- principal
class Aborto(Exception):
    """Error con mensaje para el usuario; no se ha escrito nada en el juego."""


def ensure_backup(cfg, log=print):
    """Copia los originales a copia_original/ (o la renueva si el juego se actualizo).
    Devuelve el estado (estado.json)."""
    paths = game_paths(cfg)
    state = load_state()
    os.makedirs(BACKUP, exist_ok=True)
    b_bundle = os.path.join(BACKUP, "worldmap_assets_.bundle")
    b_catalog = os.path.join(BACKUP, "catalog_1.0.bin")
    cur_bundle_sha = sha256(paths["bundle"])
    have_backup = os.path.exists(b_bundle) and os.path.exists(b_catalog)
    if not have_backup or cur_bundle_sha not in (state.get("parcheado_sha"), state.get("original_sha")):
        cat = open(paths["catalog"], "rb").read()
        size = os.path.getsize(paths["bundle"])
        crc = struct.unpack_from("<I", cat, catalog_bundle_crc_offset(cat, size))[0]
        if crc == 0:
            raise Aborto("Los archivos del juego no parecen originales (CRC a 0) y no hay copia. "
                         "Repara el juego desde el launcher y vuelve a intentarlo.")
        log("Guardando copia de los archivos originales..." if not have_backup
            else "El juego se ha actualizado: renuevo la copia de los originales...")
        shutil.copy2(paths["bundle"], b_bundle)
        shutil.copy2(paths["catalog"], b_catalog)
        state = {"original_sha": cur_bundle_sha}
        json.dump(state, open(STATE, "w"), indent=2)
    return state


def fmt_zoom(z):
    return f"{z:.2f}".rstrip("0").rstrip(".")


def _run(preview, log):
    if not preview and dofus_running():
        raise Aborto("Dofus esta abierto. Cierra todas las ventanas del juego y vuelve a intentarlo.")
    cfg = load_config()
    if migrate_config(cfg):
        save_config(cfg)
    paths = game_paths(cfg)

    state = ensure_backup(cfg, log)
    b_bundle = os.path.join(BACKUP, "worldmap_assets_.bundle")
    orig_cat = open(os.path.join(BACKUP, "catalog_1.0.bin"), "rb").read()
    crc_off = catalog_bundle_crc_offset(orig_cat, os.path.getsize(b_bundle))

    log("Leyendo catalogo y datos de mapas...")
    index = build_index(orig_cat)
    worldmaps = load_worldmaps(paths["worldmaps_data"])

    log("Abriendo bundle del mapamundi (tarda un poco)...")
    env = UnityPy.load(b_bundle)
    tex_by_path = {}
    for guid, obj in env.container.items():
        p = index.get(guid)
        if p and obj.type.name == "Texture2D":
            tex_by_path[p] = obj

    res_name = next(n for n in env.file.files if n.endswith(".resS"))
    cab_name = next(n for n in env.file.files if not n.endswith(".resS"))
    res_reader = env.file.files[res_name]
    res_data = bytearray(res_reader.bytes)

    default_size = int(cfg.get("tamano_por_defecto", 26))
    tiles = {}  # path -> [Texture2D, Image]

    def get_tile(path):
        if path not in tiles:
            t = tex_by_path[path].read()
            sd = t.m_StreamData
            raw = bytes(res_data[sd.offset: sd.offset + sd.size])
            img = Image.frombytes("RGBA", (t.m_Width, t.m_Height), raw, "bcn", 7).transpose(Image.FLIP_TOP_BOTTOM)
            tiles[path] = [t, img]
        return tiles[path][1]

    applied = 0
    for icon in cfg["iconos"]:
        style = resolve_style(cfg, icon)
        wm_id = int(icon.get("mapa", 1))
        wm = worldmaps.get(wm_id)
        if style is None or wm is None:
            log(f"  Aviso: icono en [{icon['x']},{icon['y']}] omitido (tipo o mapa inexistente)")
            continue
        size = int(style.get("tamano") or default_size)
        art = render_icon(style, size)
        if art is None:
            log(f"  Aviso: icono en [{icon['x']},{icon['y']}] omitido (no encuentro la imagen {style.get('imagen')})")
            continue
        X, Y = cell_center_px(wm, icon["x"], icon["y"])
        for z in wm["zoom"]:
            zs = fmt_zoom(z)
            cols = math.ceil(round(wm["totalWidth"] * z) / TILE)
            x0, y0 = int(round(X * z - size / 2)), int(round(Y * z - size / 2))
            for row in range(max(0, y0 // TILE), (y0 + size) // TILE + 1):
                for col in range(max(0, x0 // TILE), min(cols - 1, (x0 + size) // TILE) + 1):
                    path = f"worldmaps/{wm_id}/{zs}/{row * cols + col + 1}.jpg"
                    if path in tex_by_path:
                        get_tile(path).paste(art, (x0 - col * TILE, y0 - row * TILE), art)
        applied += 1
    log(f"  {applied} iconos dibujados en {len(tiles)} teselas")

    if preview:
        os.makedirs(PREVIEW, exist_ok=True)
        for f in os.listdir(PREVIEW):
            os.remove(os.path.join(PREVIEW, f))
        for path, (t, img) in tiles.items():
            name = path.replace("worldmaps/", "mapa").replace("/", "_").replace(".jpg", ".png")
            img.save(os.path.join(PREVIEW, name))
        log(f"Vista previa guardada en {PREVIEW}. El juego no se ha tocado.")
        return

    log(f"Recodificando {len(tiles)} teselas en BC7...")
    for path, (t, img) in tiles.items():
        sd = t.m_StreamData
        enc = etcpak.compress_bc7(img.transpose(Image.FLIP_TOP_BOTTOM).tobytes(), t.m_Width, t.m_Height, None)
        if len(enc) != sd.size:
            raise Aborto(f"Tamano BC7 inesperado en {path}: {len(enc)} != {sd.size}")
        res_data[sd.offset: sd.offset + sd.size] = enc

    # el archivo serializado (CAB) se conserva byte a byte; solo cambian los pixeles del .resS
    cab_obj = env.file.files[cab_name]
    new_res = EndianBinaryReader(bytes(res_data))
    new_res.flags = res_reader.flags
    env.file.files[res_name] = new_res
    if hasattr(cab_obj, "reader"):
        new_cab = EndianBinaryReader(bytes(cab_obj.reader.bytes))
        new_cab.flags = cab_obj.flags
        env.file.files[cab_name] = new_cab

    log("Empaquetando bundle (LZ4)...")
    out = env.file.save(packer="lz4")

    if dofus_running():  # por si se abrio mientras trabajabamos
        raise Aborto("Dofus se ha abierto durante el proceso. Cierralo y vuelve a intentarlo.")
    tmp = paths["bundle"] + ".tmp"
    with open(tmp, "wb") as f:
        f.write(out)
    os.replace(tmp, paths["bundle"])

    cat = bytearray(orig_cat)
    struct.pack_into("<I", cat, crc_off, 0)               # sin comprobacion de CRC
    struct.pack_into("<I", cat, crc_off + 4, len(out))    # nuevo tamano
    with open(paths["catalog"], "wb") as f:
        f.write(cat)

    state["parcheado_sha"] = hashlib.sha256(out).hexdigest()
    json.dump(state, open(STATE, "w"), indent=2)
    log(f"Listo: {applied} iconos aplicados. Abre Dofus para verlos.")


def aplicar(log=print):
    """Parchea el juego con los iconos de iconos.json. Devuelve True si termino bien."""
    try:
        _run(False, log)
        return True
    except Aborto as e:
        log(str(e))
        return False


def vista_previa(log=print):
    try:
        _run(True, log)
        return True
    except Aborto as e:
        log(str(e))
        return False


def main():
    ok = vista_previa() if "--vista-previa" in sys.argv else aplicar()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
