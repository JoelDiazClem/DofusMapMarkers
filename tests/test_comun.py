import copy
import json
import os
import struct
import subprocess
import sys

import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import comun as C

WM = {"origineX": 6480, "origineY": 4944, "mapWidth": 69.5, "mapHeight": 49.7,
      "totalWidth": 10000, "totalHeight": 9664}


def test_cell_center():
    assert C.cell_center_px(WM, 5, -18) == (6480 + 5.5 * 69.5, 4944 - 17.5 * 49.7)


def test_tile_count():
    assert C.tile_count(10000, 1.0) == 10
    assert C.tile_count(10000, 0.2) == 2
    assert C.tile_count(2463, 0.75) == 2


def test_tile_placements_single_tile():
    # icono de 20 px centrado en (100, 100) a zoom 1: tesela 1, esquina en (90, 90)
    got = list(C.tile_placements(1, "1", 1.0, 10, 100, 100, 20))
    assert got == [("worldmaps/1/1/1.jpg", (90, 90))]


def test_tile_placements_crosses_tile_border():
    # centrado justo en la esquina entre las teselas 1, 2, 11 y 12
    got = dict(C.tile_placements(1, "1", 1.0, 10, 1024, 1024, 20))
    assert got == {"worldmaps/1/1/1.jpg": (1014, 1014), "worldmaps/1/1/2.jpg": (-10, 1014),
                   "worldmaps/1/1/11.jpg": (1014, -10), "worldmaps/1/1/12.jpg": (-10, -10)}


def test_tile_placements_scales_with_zoom_and_clips_left_edge():
    got = dict(C.tile_placements(1, "0.2", 0.2, 2, 20, 50, 26))
    assert got == {"worldmaps/1/0.2/1.jpg": (-9, -3)}
    assert list(C.tile_placements(1, "1", 1.0, 10, -500, -500, 26)) == []


def test_tile_placements_right_edge_clamped():
    # pasa del borde derecho: no inventa una columna 11
    got = dict(C.tile_placements(1, "1", 1.0, 10, 10235, 10, 26))
    assert list(got) == ["worldmaps/1/1/10.jpg"]


def test_resolve_style_is_the_type():
    cfg = {"tipos": {"t1": {"nombre": "X", "forma": "rombo", "color": "#000000"}}}
    assert C.resolve_style(cfg, {"x": 0, "y": 0, "mapa": 1, "tipo": "t1"})["forma"] == "rombo"
    assert C.resolve_style(cfg, {"x": 0, "y": 0, "mapa": 1, "tipo": "nope"}) is None


OLD = {
    "carpeta_juego": "C:/x",
    "iconos": [
        {"x": 5, "y": -18, "forma": "circulo", "color": "#e8302a", "texto": "Z", "nota": "zaap"},
        {"x": 0, "y": 0, "forma": "estrella", "color": "#f5c518", "nota": "centro"},
        {"x": 1, "y": 1, "forma": "estrella", "color": "#f5c518", "nota": "otra nota"},
        {"x": 2, "y": 2},
    ],
}


def test_migrate_old_format_is_lossless():
    cfg = copy.deepcopy(OLD)
    assert C.migrate_config(cfg) is True
    by_xy = {(i["x"], i["y"]): i for i in cfg["iconos"]}
    for ic in cfg["iconos"]:
        assert set(ic) <= {"x", "y", "mapa", "tipo", "nota"}
        assert ic["tipo"] in cfg["tipos"] and ic["mapa"] == 1
    assert by_xy[(0, 0)]["tipo"] == by_xy[(1, 1)]["tipo"]          # mismo estilo, mismo tipo
    assert by_xy[(1, 1)]["nota"] == "otra nota"                     # la nota no se pierde
    assert cfg["tipos"][by_xy[(5, -18)]["tipo"]]["texto"] == "Z"
    assert cfg["tipos"][by_xy[(2, 2)]["tipo"]]["forma"] == "circulo"  # sin estilo: tipo por defecto
    assert cfg["tamano_por_defecto"] == 26
    assert C.migrate_config(cfg) is False


def test_migrate_keeps_per_icon_override_as_new_type():
    cfg = {"tamano_por_defecto": 26,
           "tipos": {"t1": {"nombre": "Fresno", "forma": "rombo", "color": "#2e9e44"}},
           "iconos": [{"x": 0, "y": 0, "mapa": 1, "tipo": "t1", "tamano": 40}]}
    assert C.migrate_config(cfg) is True
    ic = cfg["iconos"][0]
    assert "tamano" not in ic
    t = cfg["tipos"][ic["tipo"]]
    assert t["forma"] == "rombo" and t["tamano"] == 40 and ic["tipo"] != "t1"


def test_validate_config():
    C.validate_config({"carpeta_juego": "C:/x", "tipos": {}, "iconos": [{"x": 1, "y": 2, "mapa": 1, "tipo": "t"}]})
    for bad in ({}, {"tipos": {}, "iconos": [{"x": "1", "y": 2}]}, {"tipos": [], "iconos": []}):
        with pytest.raises(ValueError):
            C.validate_config(bad)


def test_load_config_broken_json(tmp_path):
    (tmp_path / "iconos.json").write_text("{ roto")
    with pytest.raises(ValueError) as e:
        C.load_config(str(tmp_path))
    assert "iconos.json" in str(e.value)


def test_render_icon_shape(tmp_path):
    assert C.render_icon({"forma": "estrella", "color": "#ff0000", "texto": "A"}, 26, str(tmp_path)).size == (26, 26)


def test_render_icon_clamps_size(tmp_path):
    assert C.render_icon({"forma": "circulo", "color": "#ff0000"}, 0, str(tmp_path)).size == (8, 8)
    assert C.render_icon({"forma": "circulo", "color": "#ff0000"}, 100000, str(tmp_path)).size == (128, 128)


def test_render_icon_bad_color_is_skipped(tmp_path):
    assert C.render_icon({"forma": "circulo", "color": "no-es-un-color"}, 26, str(tmp_path)) is None


def test_render_icon_images_only_inside_img_dir(tmp_path):
    img_dir = tmp_path / "imagenes"
    img_dir.mkdir()
    Image.new("RGBA", (4, 4), "red").save(img_dir / "ok.png")
    Image.new("RGBA", (4, 4), "red").save(tmp_path / "fuera.png")
    assert C.render_icon({"imagen": "ok.png"}, 26, str(img_dir)).size == (26, 26)
    assert C.render_icon({"imagen": "no_existe.png"}, 26, str(img_dir)) is None
    assert C.render_icon({"imagen": str(tmp_path / "fuera.png")}, 26, str(img_dir)) is None
    assert C.render_icon({"imagen": "../fuera.png"}, 26, str(img_dir)) is None


def test_write_json_atomic_leaves_no_temp(tmp_path):
    p = tmp_path / "a.json"
    C.write_json_atomic(str(p), {"a": 1})
    assert json.loads(p.read_text(encoding="utf-8")) == {"a": 1}
    assert os.listdir(tmp_path) == ["a.json"]


# --- segunda ronda de revisiones
def test_dofus_running_reads_bytes_in_any_console_encoding(monkeypatch):
    class R:
        stdout = '"Dofus.exe","6516","Console","1","812.000 KB"\r\n'.encode("cp850")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: R())
    assert C.dofus_running() is True
    R.stdout = "INFORMACIÓN: no hay tareas ejecutándose".encode("cp850")
    assert C.dofus_running() is False


def test_crc_offset_not_found_is_a_readable_error():
    with pytest.raises(C.Aborto):
        C.catalog_bundle_crc_offset(b"\x00" * 64, 123456)


def test_crc_offset_found():
    cat = b"\x00" * 8 + struct.pack("<I", 0xDEADBEEF) + struct.pack("<I", 562947146) + b"\x00" * 8
    assert C.catalog_bundle_crc_offset(cat, 562947146) == 8


def test_migrate_keeps_style_when_type_was_deleted():
    cfg = {"tipos": {}, "iconos": [{"x": 1, "y": 1, "tipo": "borrado", "forma": "rombo", "color": "#00ff00", "nota": "n"}]}
    C.migrate_config(cfg)
    t = cfg["tipos"][cfg["iconos"][0]["tipo"]]
    assert t["forma"] == "rombo" and t["color"] == "#00ff00"


def test_migrate_prefers_own_type_when_style_matches():
    cfg = {"tipos": {"t1": {"nombre": "Zaap", "forma": "circulo", "color": "#e8302a"},
                     "t2": {"nombre": "Banco", "forma": "circulo", "color": "#e8302a"}},
           "iconos": [{"x": 0, "y": 0, "mapa": 1, "tipo": "t2", "color": "#e8302a"}]}
    C.migrate_config(cfg)
    assert cfg["iconos"][0]["tipo"] == "t2"


@pytest.mark.parametrize("bad", [
    [], {"iconos": "x"}, {"tipos": {}, "iconos": [1]},
])
def test_load_config_bad_shape_is_readable(tmp_path, bad):
    (tmp_path / "iconos.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        C.load_config(str(tmp_path))
    assert json.loads((tmp_path / "iconos.json").read_text()) == bad   # no se reescribe


@pytest.mark.parametrize("bad", [
    {"carpeta_juego": "C:/x", "tipos": {}, "iconos": [{"x": 1, "y": 1, "mapa": "1", "tipo": "t"}]},
    {"tipos": {}, "iconos": []},
    {"carpeta_juego": "C:/x", "tipos": {"t": "no-dict"}, "iconos": []},
    {"carpeta_juego": "C:/x", "tipos": {"t": {"nombre": "a", "tamano": "grande"}}, "iconos": []},
])
def test_validate_config_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        C.validate_config(bad)


def test_oserror_message_names_the_file():
    e = PermissionError(32, "El proceso no tiene acceso", "C:/juego/worldmap_assets_.bundle")
    msg = C.mensaje_oserror(e)
    assert "worldmap_assets_.bundle" in msg and "Dofus" in msg


def test_migrate_adds_empty_layers():
    cfg = {"carpeta_juego": "x", "tipos": {}, "iconos": []}
    assert C.migrate_config(cfg) is True
    assert cfg["capas"] == [] and cfg["capas_ocultas"] == []


def test_validate_rejects_layers_that_are_not_string_lists():
    base = {"carpeta_juego": "x", "tipos": {}, "iconos": [], "capas_ocultas": []}
    for bad in ("recurso:1", [1], None):
        with pytest.raises(ValueError, match="capas"):
            C.validate_config({**base, "capas": bad})
    with pytest.raises(ValueError, match="capas"):
        C.validate_config({**base, "capas": [], "capas_ocultas": [2]})
