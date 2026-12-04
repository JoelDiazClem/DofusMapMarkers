import json
import os
import struct
import sys

import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import comun as C
import parchear as P


def test_zooms_from_index():
    idx = {"a": "worldmaps/1/0.2/1.jpg", "b": "worldmaps/1/1/3.jpg", "c": "worldmaps/2/0.25/1.jpg"}
    assert P.zooms_from_index(idx) == {1: ["0.2", "1"], 2: ["0.25"]}


def test_ensure_backup_half_patched_points_to_restaurar(tmp_path):
    """Juego con CRC a 0 y hash desconocido, pero con copia: hay que restaurar, no 'no hay copia'."""
    game = tmp_path / "juego"
    wm = game / "Dofus_Data" / "StreamingAssets" / "Content" / "Picto" / "Worldmaps"
    wm.mkdir(parents=True)
    root = tmp_path / "herramienta"
    (root / "copia_original").mkdir(parents=True)
    bundle = b"X" * 100
    (wm / C.BUNDLE_NAME).write_bytes(bundle)
    (wm / C.CATALOG_NAME).write_bytes(b"\x00" * 8 + struct.pack("<I", 0) + struct.pack("<I", len(bundle)))
    (root / "copia_original" / C.BUNDLE_NAME).write_bytes(b"orig")
    (root / "copia_original" / C.CATALOG_NAME).write_bytes(b"orig")
    C.save_state(str(root), {"original_sha": "otro"})
    cfg = {"carpeta_juego": str(game)}
    with pytest.raises(C.Aborto) as e:
        P.ensure_backup(str(root), cfg, lambda s: None)
    assert "restaurar" in str(e.value)


class FakeBundle:
    def __init__(self, paths):
        self.tex = set(paths)
        self.decoded = []

    def decode(self, path):
        self.decoded.append(path)
        return None, Image.new("RGBA", (1024, 1024))


WM = {1: {"origineX": 6480, "origineY": 4944, "mapWidth": 69.5, "mapHeight": 49.7, "totalWidth": 10000, "totalHeight": 9664}}


def test_draw_icons_touches_tiles_once_and_skips_bad_icons(tmp_path):
    a = {"nombre": "A", "visible": True, "forma": "circulo", "color": "#ff0000"}
    cfg = {"tamano_por_defecto": 26,
           "iconos": [{"x": 5, "y": -18, "mapa": 1, **a},
                      {"x": 5, "y": -18, "mapa": 1, **a},
                      {"x": 0, "y": 0, "mapa": 1, **a, "visible": False},
                      {"x": 0, "y": 0, "mapa": 99, **a},
                      {"x": 0, "y": 0, "mapa": 1, **a, "color": "no-color"}]}
    zooms = {1: ["0.2", "1"]}
    bundle = FakeBundle(["worldmaps/1/0.2/2.jpg", "worldmaps/1/1/37.jpg", "worldmaps/1/1/47.jpg"])
    lines = []
    tiles, applied = P.draw_icons(cfg, WM, zooms, bundle, str(tmp_path), lines.append)
    assert applied == 2
    assert set(tiles) == {"worldmaps/1/0.2/2.jpg", "worldmaps/1/1/37.jpg"}   # la 47 solo la tocaria [0,0]
    assert sorted(bundle.decoded) == sorted(tiles)          # cada tesela se decodifica una vez
    assert sum("omitido" in l for l in lines) == 2     # mapa 99 y color no válido; el apagado no avisa


def test_ejecutar_wrong_game_folder_is_a_readable_message(tmp_path, monkeypatch):
    (tmp_path / "iconos.json").write_text(json.dumps({"carpeta_juego": str(tmp_path / "no-existe"), "iconos": []}))
    monkeypatch.setattr(C, "dofus_running", lambda: False)
    lines = []
    assert P.ejecutar(str(tmp_path), preview=True, log=lines.append) is False
    assert any("worldmap_assets_.bundle" in l for l in lines)


def _cfg(**kw):
    return {"tamano_por_defecto": 26, "iconos": [], "capas": [], "capas_ocultas": [], **kw}


def _mk(x, y, color, **kw):
    return {"x": x, "y": y, "mapa": 1, "nombre": color, "visible": True, "forma": "circulo", "color": color, **kw}


def test_draw_icons_grid_two_entries(tmp_path):
    cfg = _cfg(iconos=[_mk(5, -18, "#ff0000"), _mk(5, -18, "#0000ff")])
    bundle = FakeBundle(["worldmaps/1/1/37.jpg"])
    tiles, applied = P.draw_icons(cfg, WM, {1: ["1"]}, bundle, str(tmp_path), lambda s: None)
    img = tiles["worldmaps/1/1/37.jpg"][1]
    # centro de [5,-18] a zoom 1 en la tesela 37: (718.25, 1002.25); 2 iconos -> huecos a +-10 px
    assert img.getpixel((708, 992))[:3] == (255, 0, 0)
    assert img.getpixel((728, 992))[:3] == (0, 0, 255)
    assert applied == 2


def test_draw_icons_with_layers(tmp_path):
    game = tmp_path / "juego"
    game.mkdir()
    Image.new("RGBA", (32, 32), (0, 255, 0, 255)).save(game / "9.png")
    capas = {"oficios": [], "pesca": None, "categorias": [], "recursos": {
        "1": {"nombre": "Con icono", "icono": "iconos_juego/9.png", "confianza": "alta", "posiciones": {"1": [[5, -18]]}},
        "2": {"nombre": "Sin icono", "icono": "iconos_juego/8.png", "confianza": "alta", "posiciones": {"1": [[0, 0]]}},
        "3": {"nombre": "Oculto", "icono": "iconos_juego/9.png", "confianza": "media", "posiciones": {"1": [[-3, -3]]}}}}
    cfg = _cfg(capas=["recurso:1", "recurso:2", "recurso:3"], capas_ocultas=["recurso:3"])
    bundle = FakeBundle(["worldmaps/1/1/37.jpg", "worldmaps/1/1/47.jpg"])
    lines = []
    tiles, applied = P.draw_icons(cfg, WM, {1: ["1"]}, bundle, str(tmp_path), lines.append, capas, str(game))
    assert set(tiles) == {"worldmaps/1/1/37.jpg"}
    assert tiles["worldmaps/1/1/37.jpg"][1].getpixel((718, 1002))[:3] == (0, 255, 0)
    assert applied == 0     # solo cuenta los iconos propios
    assert "  0 iconos propios y 1 de capas dibujados en 1 teselas" in lines
    assert [l for l in lines if "omitido" in l] == ["  Aviso: «Sin icono» omitido (no encuentro su icono)"]


def test_draw_icons_marks_underground(tmp_path):
    game = tmp_path / "juego"
    game.mkdir()
    Image.new("RGBA", (32, 32), (0, 255, 0, 255)).save(game / "9.png")
    capas = {"oficios": [], "pesca": None, "categorias": [], "recursos": {
        "1": {"nombre": "Mina", "icono": "iconos_juego/9.png", "confianza": "alta", "posiciones": {"1": [[5, -18, 1]]}}}}
    bundle = FakeBundle(["worldmaps/1/1/37.jpg"])
    tiles, _ = P.draw_icons(_cfg(capas=["recurso:1"]), WM, {1: ["1"]}, bundle, str(tmp_path), lambda s: None, capas, str(game))
    img = tiles["worldmaps/1/1/37.jpg"][1]
    assert img.getpixel((718 - 6, 1002 - 6))[:3] == (0, 255, 0)
    assert img.getpixel((718 + 7, 1002 + 7))[:3] == C.UNDERGROUND_FILL[:3]


def test_draw_icons_warns_when_a_cell_has_more_than_nine(tmp_path):
    cfg = _cfg(iconos=[_mk(5, -18, "#ff0000") for _ in range(11)])
    lines = []
    _, applied = P.draw_icons(cfg, WM, {1: ["1"]}, FakeBundle(["worldmaps/1/1/37.jpg"]), str(tmp_path), lines.append)
    assert applied == 9
    assert any("más de 9" in l for l in lines)


def test_load_layers_failure_keeps_own_icons(tmp_path, monkeypatch):
    import capas
    monkeypatch.setattr(capas, "ensure_capas", lambda root, log: (_ for _ in ()).throw(KeyError("subAreaId")))
    lines = []
    assert P.load_layers(str(tmp_path), {"capas": ["pesca"]}, lines.append) is None
    assert any("capas" in l and "propios" in l for l in lines)
    assert P.load_layers(str(tmp_path), {"capas": []}, lines.append) is None


def test_draw_icons_char_without_background(tmp_path):
    cfg = _cfg(iconos=[_mk(5, -18, "#00ff00", forma="ninguna", texto="7", tamano=40)])
    tiles, applied = P.draw_icons(cfg, WM, {1: ["1"]}, FakeBundle(["worldmaps/1/1/37.jpg"]), str(tmp_path), lambda s: None)
    img = tiles["worldmaps/1/1/37.jpg"][1]
    box = [img.getpixel((x, y))[:3] for x in range(698, 739) for y in range(982, 1023)]
    assert applied == 1 and (0, 255, 0) in box


def test_draw_icons_explains_marker_without_char(tmp_path):
    cfg = _cfg(iconos=[{**_mk(5, -18, "#fff"), "forma": "ninguna"}])
    lines = []
    P.draw_icons(cfg, WM, {1: ["1"]}, FakeBundle(["worldmaps/1/1/37.jpg"]), str(tmp_path), lines.append)
    assert any("sin fondo ni carácter" in l for l in lines)
