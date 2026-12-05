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





OLD = {
    "carpeta_juego": "C:/x",
    "iconos": [
        {"x": 5, "y": -18, "forma": "circulo", "color": "#e8302a", "texto": "Z", "nota": "zaap"},
        {"x": 0, "y": 0, "forma": "estrella", "color": "#f5c518", "nota": "centro"},
        {"x": 1, "y": 1, "forma": "estrella", "color": "#f5c518", "nota": "otra nota"},
        {"x": 2, "y": 2},
    ],
}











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








@pytest.mark.parametrize("bad", [
    [], {"iconos": "x"}, {"iconos": [1]},
])
def test_load_config_bad_shape_is_readable(tmp_path, bad):
    (tmp_path / "iconos.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        C.load_config(str(tmp_path))
    assert json.loads((tmp_path / "iconos.json").read_text()) == bad   # no se reescribe


def test_oserror_message_names_the_file():
    e = PermissionError(32, "El proceso no tiene acceso", "C:/juego/worldmap_assets_.bundle")
    msg = C.mensaje_oserror(e)
    assert "worldmap_assets_.bundle" in msg and "Dofus" in msg


def test_migrate_adds_empty_layers():
    cfg = {"carpeta_juego": "x", "iconos": []}
    assert C.migrate_config(cfg) is True
    assert cfg["capas"] == [] and cfg["capas_ocultas"] == []


def test_validate_rejects_layers_that_are_not_string_lists():
    base = {"carpeta_juego": "x", "iconos": [], "capas_ocultas": []}
    for bad in ("recurso:1", [1], None):
        with pytest.raises(ValueError, match="capas"):
            C.validate_config({**base, "capas": bad})
    with pytest.raises(ValueError, match="capas"):
        C.validate_config({**base, "capas": [], "capas_ocultas": [2]})


CAPAS = {"oficios": [], "recursos": {"303": {"nombre": "Fresno", "icono": "iconos_juego/9.png", "confianza": "media",
                                             "posiciones": {"1": [[0, 0], [1, 1, 1]]}}},
         "pesca": {"nombre": "Zona de pesca", "posiciones": {"1": [[0, 0]]}},
         "categorias": [{"id": 4, "nombre": "varios", "marcadores": {"1": [[0, 0, "Arena"]]}}]}


def test_grid_slots_sizes_and_cap():
    assert C.grid_slots(1, 26, own_size=40) == [(0, 0, 40)]
    assert C.grid_slots(1, 26) == [(0, 0, 26)]
    two = C.grid_slots(2, 26)
    assert [s for *_, s in two] == [20, 20] and two[0] == (-10, -10, 20) and two[1] == (10, -10, 20)
    assert len(C.grid_slots(9, 26)) == 9 and C.grid_slots(9, 26)[4] == (0, 0, 16)
    assert C.grid_slots(5, 26)[0] == (-16, -16, 16)
    assert len(C.grid_slots(14, 26)) == 9


def test_cell_entries_order_hidden_and_unknown():
    z = {"nombre": "Z", "visible": True, "forma": "circulo", "color": "#fff", "tamano": 30}
    cfg = {"tamano_por_defecto": 26,
           "iconos": [{"x": 0, "y": 0, "mapa": 1, **z}, {"x": 0, "y": 0, "mapa": 1, **z, "nombre": "apagado", "visible": False},
                      {"x": 3, "y": 3, "mapa": 2, **z}],
           "capas": ["categoria:4", "recurso:303", "recurso:999", "pesca"], "capas_ocultas": ["recurso:303"]}
    e = C.cell_entries(cfg, CAPAS, 1)
    assert [x["nombre"] for x in e[(0, 0)]] == ["Z", "Arena", "Zona de pesca"]
    assert e[(0, 0)][0]["tamano"] == 30 and e[(0, 0)][0]["clave"] is None
    assert e[(0, 0)][1]["clave"] == "categoria:4" and e[(0, 0)][1]["tamano"] is None
    assert (1, 1) not in e and (3, 3) not in e
    cfg["capas_ocultas"] = []
    e = C.cell_entries(cfg, CAPAS, 1)
    assert e[(1, 1)][0]["bajo_tierra"] is True and e[(1, 1)][0]["estilo"] == {"imagen": "9.png", "juego": True}
    assert e[(0, 0)][2]["nombre"] == "Fresno" and e[(0, 0)][2]["bajo_tierra"] is False
    assert C.cell_entries(cfg, None, 1).keys() == {(0, 0)}


def test_layer_styles():
    st = C.layer_style("categoria:4", CAPAS)
    assert st == {"forma": "circulo", "color": C.CATEGORY_COLORS[3], "texto": "V"}   # color según el id (4)
    assert C.layer_style("pesca", CAPAS) == C.PESCA_STYLE
    assert C.layer_style("recurso:999", CAPAS) is None and C.layer_style("raro", CAPAS) is None
    assert len(set(C.CATEGORY_COLORS)) == 12


def test_mark_underground_darkens_corner():
    im = Image.new("RGBA", (26, 26), (255, 0, 0, 255))
    out = C.mark_underground(im)
    assert out.getpixel((20, 20))[:3] == (32, 32, 32) and out.getpixel((3, 3))[:3] == (255, 0, 0)
    assert im.getpixel((20, 20))[:3] == (255, 0, 0)


def test_render_icon_game_image(tmp_path):
    (tmp_path / "juego").mkdir()
    Image.new("RGBA", (40, 40), (0, 255, 0, 255)).save(tmp_path / "juego" / "9.png")
    im = C.render_icon({"imagen": "9.png", "juego": True}, 20, str(tmp_path), str(tmp_path / "juego"))
    assert im.size == (20, 20) and im.getpixel((10, 10))[:3] == (0, 255, 0)
    assert C.render_icon({"imagen": "9.png"}, 20, str(tmp_path), str(tmp_path / "juego")) is None


def test_marker_without_name_uses_category_name():
    capas = {**CAPAS, "categorias": [{"id": 4, "nombre": "varios", "marcadores": {"1": [[2, 2, ""]]}}]}
    e = C.cell_entries({"iconos": [], "capas": ["categoria:4"], "capas_ocultas": []}, capas, 1)
    assert e[(2, 2)][0]["nombre"] == "varios"


TIPOS_CFG = {"carpeta_juego": "C:/x",
             "tipos": {"t1": {"nombre": "Zaap", "forma": "circulo", "color": "#e8302a", "texto": "Z"},
                       "t9": {"nombre": "Sin usar", "forma": "rombo", "color": "#000000"}},
             "iconos": [{"x": 5, "y": -18, "mapa": 1, "tipo": "t1", "nota": "x"},
                        {"x": 0, "y": 0, "mapa": 1, "tipo": "borrado"}]}


def test_migrate_types_into_icons():
    cfg = copy.deepcopy(TIPOS_CFG)
    assert C.migrate_config(cfg) is True
    a, b = cfg["iconos"]
    assert a == {"x": 5, "y": -18, "mapa": 1, "nombre": "Zaap", "visible": True,
                 "forma": "circulo", "color": "#e8302a", "texto": "Z", "nota": "x"}
    assert b["nombre"] == "Marcador" and b["visible"] is False
    assert b["forma"] == C.DEFAULT_STYLE["forma"] and b["color"] == C.DEFAULT_STYLE["color"]
    assert "tipos" not in cfg and cfg["estilos_capas"] == {}


def test_migrate_icon_style_overrides_type():
    cfg = copy.deepcopy(TIPOS_CFG)
    cfg["iconos"][0]["color"] = "#00ff00"
    C.migrate_config(cfg)
    assert cfg["iconos"][0]["color"] == "#00ff00" and cfg["iconos"][0]["texto"] == "Z"


def test_migrate_oldest_format_keeps_icon_style():
    cfg = {"carpeta_juego": "C:/x", "iconos": [{"x": 1, "y": 1, "forma": "estrella", "color": "#f5c518"}, {"x": 2, "y": 2}]}
    C.migrate_config(cfg)
    a, b = cfg["iconos"]
    assert a["forma"] == "estrella" and a["nombre"] == "Marcador" and a["visible"] is True and a["mapa"] == 1
    assert b["forma"] == "circulo" and b["visible"] is True


def test_migrate_is_idempotent():
    cfg = copy.deepcopy(TIPOS_CFG)
    C.migrate_config(cfg)
    assert C.migrate_config(cfg) is False


def test_validate_new_model():
    ok = {"carpeta_juego": "C:/x", "iconos": [{"x": 1, "y": 2, "mapa": 1, "nombre": "a", "visible": True, "texto": "ÑÑÑ"}],
          "estilos_capas": {}}
    C.validate_config(ok)
    for change, word in (({"visible": "si"}, "visible"), ({"tamano": "x"}, "tamaño"), ({"x": "1"}, "coordenadas")):
        bad = copy.deepcopy(ok)
        bad["iconos"][0].update(change)
        with pytest.raises(ValueError, match=word):
            C.validate_config(bad)
    with pytest.raises(ValueError, match="estilos_capas"):
        C.validate_config({**ok, "estilos_capas": []})
    with pytest.raises(ValueError):
        C.validate_config({"iconos": []})


def test_previous_real_config_migrates():
    """iconos.json tal como estaba en el repo antes de quitar los tipos."""
    cfg = {"carpeta_juego": "C:/x", "tamano_por_defecto": 26,
           "iconos": [{"x": 5, "y": -18, "mapa": 1, "tipo": "t1"}, {"x": 0, "y": 0, "mapa": 1, "tipo": "t2"}],
           "tipos": {"t1": {"nombre": "prueba: zaap de Astrub", "forma": "circulo", "color": "#e8302a", "texto": "Z"},
                     "t2": {"nombre": "prueba: [0,0]", "forma": "estrella", "color": "#f5c518"}},
           "capas": [], "capas_ocultas": []}
    C.migrate_config(cfg)
    assert [(i["nombre"], i["visible"]) for i in cfg["iconos"]] == [("prueba: zaap de Astrub", True), ("prueba: [0,0]", True)]
    assert cfg["iconos"][0]["texto"] == "Z" and "tipos" not in cfg


def test_render_char_without_background(tmp_path):
    im = C.render_icon({"forma": "ninguna", "texto": "7", "color": "#00ff00"}, 40, str(tmp_path))
    px = [im.getpixel((x, y)) for x in range(im.width) for y in range(im.height)]
    assert any(p[:3] == (0, 255, 0) and p[3] == 255 for p in px)
    assert any(p[3] == 255 and max(p[:3]) < 40 for p in px)
    assert im.getpixel((0, 0))[3] == 0
    assert C.render_icon({"forma": "ninguna", "color": "#ffffff"}, 40, str(tmp_path)) is None


def test_all_ascii_render(tmp_path):
    for code in range(0x21, 0x7F):
        im = C.render_icon({"forma": "ninguna", "texto": chr(code), "color": "#ffffff"}, 26, str(tmp_path))
        assert im is not None and im.getbbox() is not None, chr(code)


def test_cell_entries_uses_marker_size_and_name():
    cfg = {"tamano_por_defecto": 26, "capas": [], "capas_ocultas": [],
           "iconos": [{"x": 0, "y": 0, "mapa": 1, "nombre": "Mío", "visible": True, "forma": "rombo", "color": "#fff", "tamano": 40}]}
    e = C.cell_entries(cfg, None, 1)[(0, 0)][0]
    assert e["tamano"] == 40 and e["nombre"] == "Mío" and e["estilo"] == {"forma": "rombo", "color": "#fff", "tamano": 40}


def test_layer_style_overrides():
    ov = {"recurso:303": {"juego": True, "tamano": 40}, "pesca": {"forma": "ninguna", "texto": "~", "color": "#00f"},
          "recurso:999": {"forma": "rombo"}}
    assert C.layer_style("recurso:303", CAPAS, ov) == {"imagen": "9.png", "juego": True, "tamano": 40}
    assert C.layer_style("pesca", CAPAS, ov) == ov["pesca"]
    assert C.layer_style("recurso:999", CAPAS, ov) is None
    assert C.default_layer_style("recurso:303", CAPAS) == {"imagen": "9.png", "juego": True}
    cfg = {"iconos": [], "capas": ["recurso:303"], "capas_ocultas": [], "estilos_capas": ov}
    assert C.cell_entries(cfg, CAPAS, 1)[(0, 0)][0]["tamano"] == 40


def test_migrate_broken_type_keeps_own_look_visible():
    cfg = {"carpeta_juego": "C:/x", "tipos": {"t1": "no-objeto"},
           "iconos": [{"x": 1, "y": 2, "tipo": "t9", "color": "#0000ff"}, {"x": 0, "y": 0, "tipo": "t1"},
                      {"x": 3, "y": 3, "tipo": ["raro"]}]}
    C.migrate_config(cfg)
    a, b, c = cfg["iconos"]
    assert a["visible"] is True and a["color"] == "#0000ff"
    assert b["visible"] is False and c["visible"] is False


def test_load_config_keeps_a_copy_before_migrating(tmp_path):
    old = {"carpeta_juego": "C:/x", "tipos": {"t1": {"nombre": "Tesoro", "forma": "rombo", "color": "#ffd000"}}, "iconos": []}
    (tmp_path / "iconos.json").write_text(json.dumps(old), encoding="utf-8")
    C.load_config(str(tmp_path))
    assert json.loads((tmp_path / "iconos.antes-de-migrar.json").read_text(encoding="utf-8")) == old
    C.load_config(str(tmp_path))   # la copia no se pisa
    assert json.loads((tmp_path / "iconos.antes-de-migrar.json").read_text(encoding="utf-8")) == old


@pytest.mark.parametrize("change, word", [
    ({"iconos": [{"x": 1, "y": 1, "mapa": 1, "nombre": 5}]}, "nombre"),
    ({"estilos_capas": {"pesca": {"tamano": "abc"}}}, "tamaño"),
    ({"estilos_capas": {"pesca": {"texto": 7}}}, "carácter"),
])
def test_validate_rejects_bad_names_and_layer_looks(change, word):
    with pytest.raises(ValueError, match=word):
        C.validate_config({"carpeta_juego": "C:/x", "iconos": [], "estilos_capas": {}, **change})


def test_marker_without_background_or_char_takes_no_slot():
    bad = {"x": 0, "y": 0, "mapa": 1, "nombre": "vacío", "visible": True, "forma": "ninguna"}
    ok = {"x": 0, "y": 0, "mapa": 1, "nombre": "bien", "visible": True, "forma": "circulo", "color": "#fff"}
    e = C.cell_entries({"iconos": [bad, ok]}, None, 1)
    assert [x["nombre"] for x in e[(0, 0)]] == ["bien"]
    assert C.drawable({"forma": "ninguna"}) is False and C.drawable({"forma": "ninguna", "texto": "7"}) is True


def test_load_config_creates_it_from_the_example(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "C:/LA")
    (tmp_path / "iconos.ejemplo.json").write_text(json.dumps(
        {"carpeta_juego": "", "tamano_por_defecto": 26, "iconos": [], "capas": [], "capas_ocultas": [], "estilos_capas": {}}))
    cfg = C.load_config(str(tmp_path))
    assert cfg["carpeta_juego"] == os.path.join("C:/LA", "Ankama", "Dofus-dofus3") and cfg["iconos"] == []
    assert json.loads((tmp_path / "iconos.json").read_text(encoding="utf-8")) == cfg
    assert not (tmp_path / "iconos.antes-de-migrar.json").exists()


HINT_CAPAS = {"oficios": [], "recursos": {}, "pesca": None, "categorias": [
    {"id": 4, "nombre": "Varios", "icono": "iconos_juego/hint_411.png",
     "marcadores": {"1": [[0, 0, "Arena", 411], [1, 1, "Taller", 407], [2, 2, "Sin icono", None]]}}]}


def test_category_uses_game_icons_per_marker():
    assert C.default_layer_style("categoria:4", HINT_CAPAS) == {"imagen": "hint_411.png", "juego": True}
    cfg = {"iconos": [], "capas": ["categoria:4"], "capas_ocultas": [], "estilos_capas": {}}
    e = C.cell_entries(cfg, HINT_CAPAS, 1)
    assert e[(0, 0)][0]["estilo"] == {"imagen": "hint_411.png", "juego": True}
    assert e[(1, 1)][0]["estilo"] == {"imagen": "hint_407.png", "juego": True}
    assert e[(2, 2)][0]["estilo"]["texto"] == "V"            # sin icono del juego: letra de la categoría
    cfg["estilos_capas"] = {"categoria:4": {"juego": True, "tamano": 40}}
    assert C.cell_entries(cfg, HINT_CAPAS, 1)[(1, 1)][0]["estilo"] == {"imagen": "hint_407.png", "juego": True, "tamano": 40}
    cfg["estilos_capas"] = {"categoria:4": {"forma": "rombo", "color": "#fff", "texto": "X"}}
    assert C.cell_entries(cfg, HINT_CAPAS, 1)[(1, 1)][0]["estilo"] == {"forma": "rombo", "color": "#fff", "texto": "X"}
