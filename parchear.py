"""Dibuja los iconos de iconos.json sobre las imagenes del mapamundi/minimapa de Dofus 3.

Uso:
  python parchear.py --vista-previa   genera PNGs en vista_previa/ sin tocar el juego
  python parchear.py                  parchea el juego (Dofus debe estar cerrado)
  python restaurar.py                 deja los archivos originales

Siempre parte de la copia original (copia_original/), asi que se puede ejecutar
tantas veces como se quiera: los iconos no se acumulan.
"""
import contextlib
import gc
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import warnings

import etcpak
import UnityPy
from PIL import Image
from UnityPy.exceptions import UnityVersionFallbackWarning
from UnityPy.streams import EndianBinaryReader

import comun as C

# Los bundles de Dofus no guardan la version de Unity; es la del juego (UnityPlayer.dll).
UnityPy.config.FALLBACK_UNITY_VERSION = "6000.3.16f1"
warnings.filterwarnings("ignore", category=UnityVersionFallbackWarning)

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


def zooms_from_index(index):
    """{id de mapamundi: [claves de zoom tal como las escribe el catalogo, de menor a mayor]}."""
    zooms = {}
    for path in index.values():
        _, wid, zoom, _ = path.split("/")
        zooms.setdefault(int(wid), set()).add(zoom)
    return {wid: sorted(z, key=float) for wid, z in zooms.items()}


def load_worldmaps(path):
    env = UnityPy.load(path)
    out = {}
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        for ref in obj.read_typetree().get("references", {}).get("RefIds", []):
            d = ref.get("data", {})
            if "origineX" in d:
                out[int(d["id"])] = d
    return out


class WorldmapBundle:
    """El bundle de teselas: leer una tesela, sustituir sus pixeles y volver a empaquetarlo."""

    def __init__(self, path, index):
        self.env = UnityPy.load(path)
        self.tex = {index[g]: obj for g, obj in self.env.container.items()
                    if g in index and obj.type.name == "Texture2D"}
        files = self.env.file.files
        self.res_name = next(n for n in files if n.endswith(".resS"))
        self.cab_name = next(n for n in files if not n.endswith(".resS"))
        self.res_data = bytearray(files[self.res_name].bytes)

    def decode(self, path):
        """(Texture2D, imagen RGBA con el origen arriba) de una tesela."""
        t = self.tex[path].read()
        sd = t.m_StreamData
        raw = bytes(self.res_data[sd.offset: sd.offset + sd.size])
        return t, Image.frombytes("RGBA", (t.m_Width, t.m_Height), raw, "bcn", 7).transpose(Image.FLIP_TOP_BOTTOM)

    def encode(self, texture, img):
        sd = texture.m_StreamData
        enc = etcpak.compress_bc7(img.transpose(Image.FLIP_TOP_BOTTOM).tobytes(), texture.m_Width, texture.m_Height, None)
        if len(enc) != sd.size:
            raise C.Aborto(f"Tamaño BC7 inesperado en una tesela ({len(enc)} != {sd.size}).")
        self.res_data[sd.offset: sd.offset + sd.size] = enc

    def pack(self):
        """Bundle LZ4 con los pixeles nuevos; el archivo serializado (CAB) se conserva byte a byte."""
        files = self.env.file.files
        old_res, cab = files[self.res_name], files[self.cab_name]
        new_res = EndianBinaryReader(bytes(self.res_data))
        new_res.flags = old_res.flags
        files[self.res_name] = new_res
        if hasattr(cab, "reader"):
            raw_cab = EndianBinaryReader(bytes(cab.reader.bytes))
            raw_cab.flags = cab.flags
            files[self.cab_name] = raw_cab
        return self.env.file.save(packer="lz4")

    def close(self):
        """UnityPy mantiene el archivo abierto hasta que el recolector libera sus ciclos de referencias."""
        self.env = self.tex = self.res_data = None
        gc.collect()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def ensure_backup(root, cfg, log=print):
    """Copia los originales a copia_original/ (o la renueva si el juego se actualizo). Devuelve el estado."""
    game, pp = C.game_paths(cfg), C.project_paths(root)
    state = C.load_state(root)
    os.makedirs(pp["backup"], exist_ok=True)
    have_backup = all(os.path.exists(os.path.join(pp["backup"], n)) for n in (C.BUNDLE_NAME, C.CATALOG_NAME))
    current = C.sha256(game["bundle"])
    if have_backup and (current == state.get("original_sha") or current in C.known_patched(state)):
        return state

    crc = C.catalog_crc(C.read_bytes(game["catalog"]), os.path.getsize(game["bundle"]))
    if crc in (None, 0):   # parcheado (CRC 0) o catalogo que no corresponde al bundle
        if have_backup:
            raise C.Aborto("Los archivos del mapa del juego están a medio parchear. Ejecuta restaurar.py "
                           "(o «Reparar» en el launcher) y vuelve a intentarlo.")
        raise C.Aborto("Los archivos del mapa del juego no son los originales y no hay copia. "
                       "Usa «Reparar» en el launcher y vuelve a intentarlo.")
    log("Guardando copia de los archivos originales..." if not have_backup
        else "El juego se ha actualizado: renuevo la copia de los originales...")
    shutil.copy2(game["bundle"], os.path.join(pp["backup"], C.BUNDLE_NAME))
    shutil.copy2(game["catalog"], os.path.join(pp["backup"], C.CATALOG_NAME))
    state = {"original_sha": current}
    C.save_state(root, state)
    return state


def draw_icons(cfg, worldmaps, zooms, bundle, img_dir, log=print, capas=None, game_dir=None):
    """Dibuja los iconos propios y las capas activas en todas las teselas que tocan, repartidos en
    cuadricula cuando coinciden en una casilla. Devuelve ({ruta: (Texture2D, imagen)}, iconos dibujados)."""
    for icon in cfg["iconos"]:
        if icon.get("visible", True) and icon.get("mapa", 1) not in worldmaps:
            log(f"  Aviso: icono en [{icon['x']},{icon['y']}] omitido (su mapa ya no existe)")
        elif icon.get("visible", True) and not C.drawable(C.icon_style(icon)):
            log(f"  Aviso: icono en [{icon['x']},{icon['y']}] omitido (sin fondo ni carácter)")
    tiles, arts, warned = {}, {}, set()
    applied = layered = crowded = 0
    base = cfg["tamano_por_defecto"]
    for wm_id in sorted(zooms):
        wm = worldmaps.get(wm_id)
        if wm is None:
            continue
        for (x, y), entries in C.cell_entries(cfg, capas, wm_id).items():
            slots = C.grid_slots(len(entries), base, entries[0]["tamano"])
            crowded += len(entries) > len(slots)
            cx, cy = C.cell_center_px(wm, x, y)
            for entry, (dx, dy, size) in zip(entries, slots):
                key = (json.dumps(entry["estilo"], sort_keys=True), size, entry["bajo_tierra"])
                if key not in arts:
                    art = C.render_icon(entry["estilo"], size, img_dir, game_dir)
                    arts[key] = C.mark_underground(art) if art and entry["bajo_tierra"] else art
                art = arts[key]
                if art is None:
                    what = f"«{entry['nombre']}»" if entry["clave"] else f"icono en [{x},{y}]"
                    why = "no encuentro su icono" if entry["clave"] else "imagen o color no válidos"
                    if what not in warned:
                        warned.add(what)
                        log(f"  Aviso: {what} omitido ({why})")
                    continue
                for zk in zooms[wm_id]:
                    escala = float(zk)
                    cols = C.tile_count(wm["totalWidth"], escala)
                    for path, pos in C.tile_placements(wm_id, zk, escala, cols, cx + dx, cy + dy, art.width):
                        if path in bundle.tex:
                            if path not in tiles:
                                tiles[path] = bundle.decode(path)
                            tiles[path][1].paste(art, pos, art)
                if entry["clave"]:
                    layered += 1
                else:
                    applied += 1
    if crowded:
        log(f"  Aviso: {crowded} casillas tienen más de 9 iconos; solo se ven los 9 primeros")
    log(f"  {applied} iconos propios y {layered} de capas dibujados en {len(tiles)} teselas")
    return tiles, applied


def load_layers(root, cfg, log=print):
    """Datos de las capas activas, o None. Si no se pueden preparar, se avisa y se sigue sin ellas."""
    if not cfg.get("capas"):
        return None
    try:
        import capas   # lee los datos del juego; solo hace falta con capas activas
        return capas.ensure_capas(root, log)
    except Exception as e:  # un cambio de formato del juego no debe impedir pintar los iconos propios
        detalle = C.mensaje_oserror(e) if isinstance(e, OSError) else f"{type(e).__name__}: {e}"
        log(f"  Aviso: no puedo preparar las capas ({detalle}); se aplican solo los iconos propios.")
        return None


def write_preview(root, tiles, log=print):
    out = C.project_paths(root)["preview"]
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    for path, (_, img) in tiles.items():
        img.save(os.path.join(out, path.replace("worldmaps/", "mapa").replace("/", "_").replace(".jpg", ".png")))
    log(f"Vista previa guardada en {out}. El juego no se ha tocado.")


def write_game(root, game, bundle, tiles, orig_cat, orig_size, state, log=print):
    crc_off = C.catalog_bundle_crc_offset(orig_cat, orig_size)
    log(f"Recodificando {len(tiles)} teselas en BC7...")
    for texture, img in tiles.values():
        bundle.encode(texture, img)
    log("Empaquetando bundle (LZ4)...")
    data = bundle.pack()
    if C.dofus_running():
        raise C.Aborto("Dofus se ha abierto durante el proceso. Ciérralo y vuelve a intentarlo.")
    # el estado se guarda antes de tocar el juego: si algo se corta, restaurar.py reconoce el bundle
    state["parcheado_anterior_sha"] = state.get("parcheado_sha")
    state["parcheado_sha"] = hashlib.sha256(data).hexdigest()
    C.save_state(root, state)
    cat = bytearray(orig_cat)
    struct.pack_into("<I", cat, crc_off, 0)              # sin comprobacion de CRC
    struct.pack_into("<I", cat, crc_off + 4, len(data))  # nuevo tamano
    try:
        C.write_bytes_atomic(game["bundle"], data)
        C.write_bytes_atomic(game["catalog"], bytes(cat))
    except OSError as e:
        raise C.Aborto(C.mensaje_oserror(e) + " El juego puede haber quedado a medio parchear: "
                       "ejecuta restaurar.py antes de abrir Dofus.") from e


def ejecutar(root=C.HERE, preview=False, log=print, config_lock=None):
    """Parchea el juego (o solo genera la vista previa). True si termino bien."""
    try:
        if not preview and C.dofus_running():
            raise C.Aborto("Dofus está abierto. Cierra todas las ventanas del juego y vuelve a intentarlo.")
        with config_lock or contextlib.nullcontext():
            cfg = C.load_config(root)
        game, pp = C.game_paths(cfg), C.project_paths(root)
        state = ensure_backup(root, cfg, log)
        b_bundle = os.path.join(pp["backup"], C.BUNDLE_NAME)
        orig_cat = C.read_bytes(os.path.join(pp["backup"], C.CATALOG_NAME))

        capas = load_layers(root, cfg, log)
        log("Leyendo catálogo y datos de mapas...")
        index = build_index(orig_cat)
        worldmaps = load_worldmaps(game["worldmaps_data"])
        log("Abriendo el bundle del mapamundi (tarda un poco)...")
        with WorldmapBundle(b_bundle, index) as bundle:
            tiles, applied = draw_icons(cfg, worldmaps, zooms_from_index(index), bundle, pp["imagenes"], log,
                                        capas, os.path.join(pp["cache"], "iconos_juego"))
            if preview:
                write_preview(root, tiles, log)
                return True
            write_game(root, game, bundle, tiles, orig_cat, os.path.getsize(b_bundle), state, log)
        log(f"Listo: {applied} iconos propios aplicados{' y las capas activas' if capas else ''}. Abre Dofus para verlos.")
        return True
    except (C.Aborto, ValueError) as e:
        log(str(e))
        return False
    except OSError as e:
        log(C.mensaje_oserror(e))
        return False


def main():
    sys.exit(0 if ejecutar(preview="--vista-previa" in sys.argv) else 1)


if __name__ == "__main__":
    main()
