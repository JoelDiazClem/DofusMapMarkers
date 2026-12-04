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
    cfg = {"tamano_por_defecto": 26,
           "tipos": {"t1": {"nombre": "A", "forma": "circulo", "color": "#ff0000"},
                     "t2": {"nombre": "B", "forma": "circulo", "color": "no-color"}},
           "iconos": [{"x": 5, "y": -18, "mapa": 1, "tipo": "t1"},
                      {"x": 5, "y": -18, "mapa": 1, "tipo": "t1"},
                      {"x": 0, "y": 0, "mapa": 1, "tipo": "borrado"},
                      {"x": 0, "y": 0, "mapa": 99, "tipo": "t1"},
                      {"x": 0, "y": 0, "mapa": 1, "tipo": "t2"}]}
    zooms = {1: ["0.2", "1"]}
    bundle = FakeBundle(["worldmaps/1/0.2/2.jpg", "worldmaps/1/1/37.jpg", "worldmaps/1/1/47.jpg"])
    lines = []
    tiles, applied = P.draw_icons(cfg, WM, zooms, bundle, str(tmp_path), lines.append)
    assert applied == 2
    assert set(tiles) == {"worldmaps/1/0.2/2.jpg", "worldmaps/1/1/37.jpg"}   # la 47 solo la tocaria [0,0]
    assert sorted(bundle.decoded) == sorted(tiles)          # cada tesela se decodifica una vez
    assert sum("omitido" in l for l in lines) == 3


def test_ejecutar_wrong_game_folder_is_a_readable_message(tmp_path, monkeypatch):
    (tmp_path / "iconos.json").write_text(json.dumps({"carpeta_juego": str(tmp_path / "no-existe"), "tipos": {}, "iconos": []}))
    monkeypatch.setattr(C, "dofus_running", lambda: False)
    lines = []
    assert P.ejecutar(str(tmp_path), preview=True, log=lines.append) is False
    assert any("worldmap_assets_.bundle" in l for l in lines)
