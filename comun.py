"""Piezas compartidas por el parcheador, el editor y restaurar: rutas, estado, configuracion,
geometria del mapa y dibujo de iconos. Solo depende de Pillow."""
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import tempfile

from PIL import Image, ImageColor, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
TILE = 1024
BUNDLE_NAME = "worldmap_assets_.bundle"
CATALOG_NAME = "catalog_1.0.bin"
DEFAULT_SIZE = 26
MIN_SIZE, MAX_SIZE = 8, 128
STYLE_KEYS = ("forma", "color", "texto", "tamano", "imagen")
DEFAULT_STYLE = {"forma": "circulo", "color": "#e8302a"}
GRID_MAX = 9
# un color por categoria de marcador del mapamundi, segun su id (estable aunque el juego anada categorias)
CATEGORY_COLORS = ["#e8302a", "#3a8ee8", "#f2c230", "#2fae5a", "#9b59d0", "#f08a24",
                   "#1fb5b0", "#e04f9a", "#8c6a3f", "#7f8c8d", "#b8d335", "#3d4fd6"]
PESCA_STYLE = {"forma": "rombo", "color": "#2f7fd6", "texto": "P"}
UNDERGROUND_FILL = (32, 32, 32, 255)


class Aborto(Exception):
    """Error con un mensaje para el usuario; no se ha escrito nada en el juego."""


def project_paths(root):
    return {
        "config": os.path.join(root, "iconos.json"),
        "backup": os.path.join(root, "copia_original"),
        "state": os.path.join(root, "estado.json"),
        "preview": os.path.join(root, "vista_previa"),
        "imagenes": os.path.join(root, "imagenes"),
        "cache": os.path.join(root, "cache"),
    }


def game_paths(cfg):
    content = os.path.join(cfg["carpeta_juego"], "Dofus_Data", "StreamingAssets", "Content")
    wm = os.path.join(content, "Picto", "Worldmaps")
    return {
        "bundle": os.path.join(wm, BUNDLE_NAME),
        "catalog": os.path.join(wm, CATALOG_NAME),
        "worldmaps_data": os.path.join(content, "Data", "data_assets_worldmapsdataroot.asset.bundle"),
    }


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_bytes_atomic(path, data):
    """Escribe en un temporal de la misma carpeta y lo mueve encima: nunca queda a medias."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write_json_atomic(path, obj):
    write_bytes_atomic(path, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def load_state(root):
    p = project_paths(root)["state"]
    return read_json(p) if os.path.exists(p) else {}


def save_state(root, state):
    write_json_atomic(project_paths(root)["state"], state)


def known_patched(state):
    return {s for s in (state.get("parcheado_sha"), state.get("parcheado_anterior_sha")) if s}


def catalog_bundle_crc_offset(cat, bundle_size):
    """En las opciones del bundle del catalogo, el CRC (u32) va justo antes del tamano del bundle."""
    pos = [m.start() for m in re.finditer(re.escape(struct.pack("<I", bundle_size)), cat)]
    if len(pos) != 1:
        raise Aborto("No reconozco el catálogo del mapa del juego (quizá está a medio parchear). "
                     "Ejecuta restaurar.py o usa «Reparar» en el launcher.")
    return pos[0] - 4


def catalog_crc(cat, bundle_size):
    """CRC que el catalogo guarda para el bundle, o None si el catalogo no corresponde a ese bundle."""
    try:
        return struct.unpack_from("<I", cat, catalog_bundle_crc_offset(cat, bundle_size))[0]
    except Aborto:
        return None


def dofus_running():
    # se comparan bytes: tasklist escribe en la pagina de codigos de la consola, no en UTF-8
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dofus.exe", "/NH", "/FO", "CSV"],
                         capture_output=True).stdout or b""
    return b'"Dofus.exe"' in out


def mensaje_oserror(e):
    """Mensaje en español para un error de disco, con el archivo afectado."""
    archivo = os.path.basename(str(e.filename)) if getattr(e, "filename", None) else "un archivo"
    if isinstance(e, FileNotFoundError):
        return f"No encuentro {archivo}. Revisa que «carpeta_juego» en iconos.json apunte a tu instalación de Dofus 3."
    if isinstance(e, PermissionError):
        return (f"No puedo escribir {archivo}: otro programa lo está usando (Dofus, el launcher o el antivirus). "
                "Ciérralo y vuelve a intentarlo.")
    return f"Error de disco con {archivo}: {e.strerror or e}."


# Un marcador es {x, y, mapa, nombre, visible} mas su aspecto (STYLE_KEYS) y una nota opcional.
def icon_style(icon):
    """Claves de aspecto de un marcador."""
    return {k: icon[k] for k in STYLE_KEYS if k in icon}


def drawable(style):
    """False si el aspecto no tiene nada que dibujar (sin fondo y sin caracter ni imagen)."""
    return not (style.get("forma") == "ninguna" and not style.get("texto") and not style.get("imagen"))


def migrate_config(cfg):
    """Lleva cualquier configuracion antigua al modelo actual (sin tipos). True si cambio algo."""
    before = json.dumps(cfg, sort_keys=True)
    cfg.setdefault("tamano_por_defecto", DEFAULT_SIZE)
    cfg.setdefault("capas", [])
    cfg.setdefault("capas_ocultas", [])
    cfg.setdefault("estilos_capas", {})
    tipos = cfg.pop("tipos", {})
    for icon in cfg.setdefault("iconos", []):
        icon.setdefault("mapa", 1)
        if "tipo" in icon:
            tid = icon.pop("tipo")
            tipo = tipos.get(tid) if isinstance(tipos, dict) and isinstance(tid, str) else None
            if not isinstance(tipo, dict):
                # hoy un icono cuyo tipo se borro no se dibuja: si no tiene aspecto propio, llega apagado
                if not icon_style(icon):
                    icon.setdefault("visible", False)
                tipo = DEFAULT_STYLE
            for k in STYLE_KEYS:
                if k in tipo:
                    icon.setdefault(k, tipo[k])
            icon.setdefault("nombre", tipo.get("nombre", "Marcador"))
        elif not icon_style(icon):
            icon.update(DEFAULT_STYLE)
        icon.setdefault("nombre", "Marcador")
        icon.setdefault("visible", True)
    return json.dumps(cfg, sort_keys=True) != before


def check_shape(cfg):
    """Comprobacion minima antes de migrar: que sea un objeto con una lista de iconos que son objetos."""
    if not isinstance(cfg, dict):
        raise ValueError("iconos.json debe ser un objeto JSON ({...}).")
    if not isinstance(cfg.get("iconos", []), list):
        raise ValueError("En iconos.json, «iconos» debe ser una lista.")
    if not all(isinstance(i, dict) for i in cfg.get("iconos", [])):
        raise ValueError("En iconos.json, cada icono debe ser un objeto {x, y, mapa, ...}.")


def validate_config(cfg):
    """Lanza ValueError con un mensaje legible si la configuracion no tiene la forma esperada."""
    check_shape(cfg)
    if "iconos" not in cfg:
        raise ValueError("falta «iconos» en iconos.json")
    if not isinstance(cfg.get("carpeta_juego"), str):
        raise ValueError("falta «carpeta_juego» (la carpeta de Dofus 3) en iconos.json")
    if not isinstance(cfg.get("estilos_capas", {}), dict) or not all(
            isinstance(v, dict) for v in cfg.get("estilos_capas", {}).values()):
        raise ValueError("en iconos.json, «estilos_capas» debe ser un objeto de aspectos")
    is_int = lambda v: type(v) is int
    for k in ("capas", "capas_ocultas"):
        v = cfg.get(k, [])
        if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            raise ValueError(f"en iconos.json, «{k}» debe ser una lista de textos")
    for i in cfg["iconos"]:
        if not (is_int(i.get("x")) and is_int(i.get("y")) and is_int(i.get("mapa", 1))):
            raise ValueError("hay un icono cuyas coordenadas o mapa no son números enteros")
        if "tamano" in i and not is_int(i["tamano"]):
            raise ValueError(f"el tamaño del marcador «{i.get('nombre', '')}» debe ser un número entero")
        if not isinstance(i.get("visible", True), bool):
            raise ValueError(f"«visible» del marcador «{i.get('nombre', '')}» debe ser true o false")
        if not isinstance(i.get("texto", ""), str):
            raise ValueError(f"el carácter del marcador «{i.get('nombre', '')}» debe ser texto")
        if not isinstance(i.get("nombre", ""), str):
            raise ValueError("el nombre de un marcador debe ser texto")
    for key, st in cfg.get("estilos_capas", {}).items():
        if "tamano" in st and not is_int(st["tamano"]):
            raise ValueError(f"el tamaño del aspecto de la capa «{key}» debe ser un número entero")
        if not isinstance(st.get("texto", ""), str):
            raise ValueError(f"el carácter del aspecto de la capa «{key}» debe ser texto")


def load_config(root):
    """Lee, migra (guardando si hizo falta) y valida iconos.json. Si no existe, lo crea desde iconos.ejemplo.json."""
    path = project_paths(root)["config"]
    example = os.path.join(root, "iconos.ejemplo.json")
    if not os.path.exists(path) and os.path.exists(example):
        # iconos.json es personal (no se sube al repositorio): se parte del ejemplo con la carpeta habitual del juego
        cfg = read_json(example)
        cfg["carpeta_juego"] = cfg.get("carpeta_juego") or os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "Ankama", "Dofus-dofus3")
        write_json_atomic(path, cfg)
    try:
        cfg = read_json(path)
    except ValueError as e:
        raise ValueError(f"iconos.json no es válido ({e}). Corrígelo; si lo borras, se crea uno vacío (perderías tus marcadores).") from e
    check_shape(cfg)
    original = json.loads(json.dumps(cfg))
    if migrate_config(cfg):
        backup = os.path.join(root, "iconos.antes-de-migrar.json")
        if not os.path.exists(backup):   # copia del formato anterior, por si se echa algo de menos
            write_json_atomic(backup, original)
        write_json_atomic(path, cfg)
    validate_config(cfg)
    return cfg


def cell_center_px(wm, x, y):
    """Centro de la casilla [x,y] en pixeles del mapamundi a zoom 1."""
    return (wm["origineX"] + (x + 0.5) * wm["mapWidth"],
            wm["origineY"] + (y + 0.5) * wm["mapHeight"])


def tile_count(length, escala):
    return math.ceil(round(length * escala) / TILE)


def tile_placements(wm_id, zoom_key, escala, cols, X, Y, size):
    """Teselas que toca un icono de `size` px centrado en (X, Y) (zoom 1) y su esquina dentro de cada una."""
    x0, y0 = int(round(X * escala - size / 2)), int(round(Y * escala - size / 2))
    for row in range(max(0, y0 // TILE), (y0 + size) // TILE + 1):
        for col in range(max(0, x0 // TILE), min(cols - 1, (x0 + size) // TILE) + 1):
            yield f"worldmaps/{wm_id}/{zoom_key}/{row * cols + col + 1}.jpg", (x0 - col * TILE, y0 - row * TILE)


def _font(size):
    for name in ("arialbd.ttf", "seguisb.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _star_points(cx, cy, r_out, r_in, n=5):
    return [(cx + (r_out if k % 2 == 0 else r_in) * math.cos(-math.pi / 2 + k * math.pi / n),
             cy + (r_out if k % 2 == 0 else r_in) * math.sin(-math.pi / 2 + k * math.pi / n))
            for k in range(2 * n)]


def _render_image(name, size, img_dir):
    name = str(name)
    if os.path.basename(name) != name or name in (".", ".."):
        return None  # solo nombres de archivo dentro de imagenes/
    try:
        im = Image.open(os.path.join(img_dir, name)).convert("RGBA")
    except OSError:
        return None
    im.thumbnail((size, size), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size))
    canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
    return canvas


def render_icon(style, size, img_dir, game_dir=None):
    """Imagen RGBA cuadrada con el icono centrado, o None si no se puede dibujar (imagen o color invalidos).
    Los estilos con "juego" usan un icono extraido del juego (game_dir) en vez de uno de imagenes/."""
    size = max(MIN_SIZE, min(MAX_SIZE, int(size)))
    if style.get("imagen"):
        base = game_dir if style.get("juego") else img_dir
        return _render_image(style["imagen"], size, base) if base else None
    try:
        color = ImageColor.getrgb(style.get("color", DEFAULT_STYLE["color"]))[:3]
    except ValueError:
        return None

    ss = 4  # supersampling para bordes suaves
    S = size * ss
    im = Image.new("RGBA", (S, S))
    d = ImageDraw.Draw(im)
    txt = style.get("texto")
    if style.get("forma") == "ninguna":
        if not txt:
            return None
        # sin fondo: el caracter en su color con un trazo oscuro, legible sobre cualquier zona del mapa
        f = _font(int(S * (0.8 if len(txt) == 1 else 0.55)))
        d.text((S / 2, S / 2), txt, font=f, fill=color + (255,), anchor="mm",
               stroke_width=max(2, round(S * 0.07)), stroke_fill=(20, 20, 20, 255))
        return im.resize((size, size), Image.LANCZOS)
    edge, shadow = (255, 255, 255, 255), (0, 0, 0, 110)
    c, r, sh = S / 2, S / 2 - 2 * ss, 1.5 * ss
    forma = style.get("forma", "circulo")
    if forma == "estrella":
        d.polygon(_star_points(c + sh, c + sh, r, r * 0.45), fill=shadow)
        d.polygon(_star_points(c, c, r, r * 0.45), fill=edge)
        d.polygon(_star_points(c, c, r - 2.2 * ss, (r - 2.2 * ss) * 0.45), fill=color)
    elif forma == "cuadrado":
        q = r - 2 * ss
        d.rounded_rectangle([c - r + sh, c - r + sh, c + r + sh, c + r + sh], radius=r * 0.3, fill=shadow)
        d.rounded_rectangle([c - r, c - r, c + r, c + r], radius=r * 0.3, fill=edge)
        d.rounded_rectangle([c - q, c - q, c + q, c + q], radius=q * 0.3, fill=color)
    elif forma == "rombo":
        dia = lambda k, o=0: [(c + o, c - k + o), (c + k + o, c + o), (c + o, c + k + o), (c - k + o, c + o)]
        d.polygon(dia(r, sh), fill=shadow)
        d.polygon(dia(r), fill=edge)
        d.polygon(dia(r - 2.8 * ss), fill=color)
    else:
        q = r - 2 * ss
        d.ellipse([c - r + sh, c - r + sh, c + r + sh, c + r + sh], fill=shadow)
        d.ellipse([c - r, c - r, c + r, c + r], fill=edge)
        d.ellipse([c - q, c - q, c + q, c + q], fill=color)

    if txt:
        f = _font(int(S * (0.55 if len(txt) == 1 else 0.42)))
        lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
        d.text((c, c + ss), txt, font=f, fill=(20, 20, 20, 255) if lum > 170 else (255, 255, 255, 255), anchor="mm")
    return im.resize((size, size), Image.LANCZOS)


def mark_underground(img):
    """Copia del icono con un punto oscuro de borde blanco abajo a la derecha (recurso bajo tierra)."""
    out = img.copy()
    w, h = out.size
    d = max(4, round(min(w, h) * 0.4))
    ImageDraw.Draw(out).ellipse([w - d - 1, h - d - 1, w - 1, h - 1], fill=UNDERGROUND_FILL,
                                outline=(255, 255, 255, 255), width=max(1, d // 6))
    return out


def grid_slots(n, base, own_size=None):
    """Centros (relativos al centro de la casilla) y lado de cada icono cuando hay n en la misma casilla."""
    n = min(n, GRID_MAX)
    if n <= 1:
        return [(0, 0, own_size or base)][:n]
    side, factor = (2, 0.75) if n <= 4 else (3, 0.6)
    s = round(base * factor)
    offsets = [(k - (side - 1) / 2) * s for k in range(side)]
    return [(dx, dy, s) for dy in offsets for dx in offsets][:n]


def layer_style(key, capas, overrides=None):
    """Estilo de una capa: el que eligio el usuario (estilos_capas) o el de por defecto; None si no existe.
    Para un recurso, {"juego": true, ...} conserva el icono del objeto y cambia solo lo demas (p. ej. el tamano)."""
    default = default_layer_style(key, capas)
    own = (overrides or {}).get(key)
    if default is None or own is None:
        return default
    return {**default, **own} if own.get("juego") and default.get("juego") else dict(own)


def default_layer_style(key, capas):
    """Estilo de dibujo por defecto de una capa ("recurso:<id>", "pesca", "categoria:<id>"), o None si no existe."""
    kind, _, ident = key.partition(":")
    if kind == "recurso" and ident in capas.get("recursos", {}):
        return {"imagen": os.path.basename(capas["recursos"][ident]["icono"]), "juego": True}
    if kind == "pesca" and not ident and capas.get("pesca"):
        return dict(PESCA_STYLE)
    if kind == "categoria":
        for cat in capas.get("categorias", []):
            if str(cat["id"]) == ident:
                if cat.get("icono"):
                    return {"imagen": os.path.basename(cat["icono"]), "juego": True}
                return category_letter_style(cat)
    return None


def category_letter_style(cat):
    """Circulo con la inicial de la categoria: para marcadores sin icono del juego."""
    return {"forma": "circulo", "color": CATEGORY_COLORS[(cat["id"] - 1) % len(CATEGORY_COLORS)],
            "texto": (cat["nombre"][:1] or "?").upper()}


def _layer_points(key, capas, wm_id):
    """(x, y, bajo_tierra, nombre, estilo propio del punto o None) de cada posicion de la capa en ese mapamundi."""
    kind, _, ident = key.partition(":")
    wm = str(wm_id)
    if kind == "recurso":
        r = capas["recursos"][ident]
        return [(p[0], p[1], len(p) > 2 and p[2] == 1, r["nombre"], None) for p in r["posiciones"].get(wm, [])]
    if kind == "pesca":
        return [(p[0], p[1], len(p) > 2 and p[2] == 1, capas["pesca"]["nombre"], None)
                for p in capas["pesca"]["posiciones"].get(wm, [])]
    cat = next(c for c in capas["categorias"] if str(c["id"]) == ident)
    # cada marcador lleva el icono que tiene en el juego; sin el, la letra de la categoria
    return [(p[0], p[1], False, (p[2] if len(p) > 2 else "") or cat["nombre"],
             {"imagen": f"hint_{p[3]}.png", "juego": True} if len(p) > 3 and p[3] is not None else category_letter_style(cat))
            for p in cat["marcadores"].get(wm, [])]


def cell_entries(cfg, capas, wm_id):
    """{(x, y): [entrada]} de un mapamundi: iconos propios primero y luego las capas activas en su orden.
    Entrada: {"estilo", "tamano" (None = el por defecto), "bajo_tierra", "nombre", "clave" (None si es propio)}."""
    cells = {}
    for icon in cfg.get("iconos", []):
        if not icon.get("visible", True) or icon.get("mapa", 1) != wm_id or not drawable(icon_style(icon)):
            continue
        cells.setdefault((icon["x"], icon["y"]), []).append(
            {"estilo": icon_style(icon), "tamano": icon.get("tamano"),
             "bajo_tierra": False, "nombre": icon.get("nombre", "Marcador"), "clave": None})
    if not capas:
        return cells
    hidden = set(cfg.get("capas_ocultas", []))
    for key in cfg.get("capas", []):
        style = layer_style(key, capas, cfg.get("estilos_capas"))
        if style is None or key in hidden:
            continue
        for x, y, under, nombre, own in _layer_points(key, capas, wm_id):
            here = cells.setdefault((x, y), [])
            same = next((e for e in here if e["clave"] == key), None)
            if same is None:   # un icono por casilla y capa
                # el icono propio del punto se usa mientras la capa tenga su aspecto del juego (quiza con otro tamano)
                st = style
                if own and style.get("juego"):
                    st = {**own, **{k: v for k, v in style.items() if k not in ("imagen", "juego")}} if own.get("juego")                         else dict(own)
                here.append({"estilo": st, "tamano": style.get("tamano"), "bajo_tierra": under, "nombre": nombre,
                             "clave": key})
            else:
                same["bajo_tierra"] = same["bajo_tierra"] and under   # la superficie manda
                if nombre not in same["nombre"].split(" · "):
                    same["nombre"] += " · " + nombre
    return cells
