import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import parchear as P

WM = {"origineX": 6480, "origineY": 4944, "mapWidth": 69.5, "mapHeight": 49.7}


def test_cell_center():
    assert P.cell_center_px(WM, 5, -18) == (6480 + 5.5 * 69.5, 4944 - 17.5 * 49.7)


def test_pixel_to_cell_negative():
    assert P.pixel_to_cell(WM, *P.cell_center_px(WM, -30, -55)) == (-30, -55)
    assert P.pixel_to_cell(WM, 6480 - 1, 4944 - 1) == (-1, -1)


def test_resolve_style():
    cfg = {"tipos": {"t1": {"nombre": "X", "forma": "rombo", "color": "#000"}}}
    s = P.resolve_style(cfg, {"x": 0, "y": 0, "tipo": "t1", "tamano": 30})
    assert s["forma"] == "rombo"
    assert s["tamano"] == 30


def test_resolve_style_missing_type():
    cfg = {"tipos": {}}
    assert P.resolve_style(cfg, {"x": 0, "y": 0, "tipo": "nope"}) is None


OLD = {
    "carpeta_juego": "C:/x",
    "tamano_por_defecto": 26,
    "iconos": [
        {"x": 5, "y": -18, "forma": "circulo", "color": "#e8302a", "texto": "Z", "nota": "prueba: zaap de Astrub"},
        {"x": 0, "y": 0, "forma": "estrella", "color": "#f5c518", "nota": "prueba: [0,0]"},
    ],
}


def test_migrate_config():
    cfg = copy.deepcopy(OLD)
    assert P.migrate_config(cfg) is True
    assert len(cfg["tipos"]) == 2
    names = sorted(t["nombre"] for t in cfg["tipos"].values())
    assert names == ["prueba: [0,0]", "prueba: zaap de Astrub"]
    for ic in cfg["iconos"]:
        assert ic["tipo"] in cfg["tipos"]
        assert ic["mapa"] == 1
        assert set(ic) == {"x", "y", "mapa", "tipo"}
    z = next(i for i in cfg["iconos"] if i["x"] == 5)
    assert cfg["tipos"][z["tipo"]]["texto"] == "Z"
    assert P.migrate_config(cfg) is False


def test_migrate_config_shares_identical_styles():
    cfg = {"iconos": [{"x": 1, "y": 1, "forma": "rombo", "color": "#123456"},
                      {"x": 2, "y": 2, "forma": "rombo", "color": "#123456"}]}
    P.migrate_config(cfg)
    assert len(cfg["tipos"]) == 1
    assert cfg["iconos"][0]["tipo"] == cfg["iconos"][1]["tipo"]


def test_render_icon_missing_image():
    assert P.render_icon({"imagen": "no_existe.png"}, 26) is None


def test_render_icon_shape_size():
    im = P.render_icon({"forma": "estrella", "color": "#ff0000", "texto": "A"}, 26)
    assert im.size == (26, 26)
