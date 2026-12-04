import copy
import json
import os
import sys

import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import comun as C

WM = {"origineX": 6480, "origineY": 4944, "mapWidth": 69.5, "mapHeight": 49.7,
      "totalWidth": 10000, "totalHeight": 9664}


def test_cell_center():
    assert C.cell_center_px(WM, 5, -18) == (6480 + 5.5 * 69.5, 4944 - 17.5 * 49.7)


def test_tile_cols():
    assert C.tile_cols(10000, 1.0) == 10
    assert C.tile_cols(10000, 0.2) == 2
    assert C.tile_cols(2463, 0.75) == 2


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
