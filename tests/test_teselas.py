import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import teselas as T

WM = {"origineX": 0, "origineY": 0, "mapWidth": 69.5, "mapHeight": 49.7, "totalWidth": 2000, "totalHeight": 1000}


def test_worldmaps_json_has_game_names(monkeypatch):
    monkeypatch.setattr(T.P, "load_worldmaps", lambda path: {1: {**WM, "nameId": 10}, 2: {**WM, "nameId": 11}})
    out = T._worldmaps_json({"worldmaps_data": "x"}, {1: ["1"], 2: ["1"]}, {10: "Mundo de los Doce"}.get)
    assert out["1"]["nombre"] == "Mundo de los Doce"
    assert out["2"]["nombre"] == "Mapa 2"          # sin texto en el juego
