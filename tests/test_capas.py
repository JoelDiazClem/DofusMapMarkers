import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import capas
import juego


def _leb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def test_load_texts(tmp_path):
    strings = [(5, "Fresno"), (6, "Ñu")]
    start = 7 + 8 * len(strings)
    table, body = b"", b""
    for i, s in strings:
        table += struct.pack("<II", i, start + len(body))
        raw = s.encode("utf-8")
        body += _leb(len(raw)) + raw
    p = tmp_path / "es.bin"
    p.write_bytes(b"\x01" * 7 + table + body)
    t = juego.load_texts(str(p))
    assert t(5) == "Fresno" and t(6) == "Ñu" and t(7) is None


TEXTS = {1: "Leñador", 2: "Pescador", 10: "Madera de fresno", 11: "Gobio", 20: "Varios", 21: "Arena"}


def build():
    maps_info = {1: {"posX": 0, "posY": 0, "worldMap": 1},
                 2: {"posX": 0, "posY": 0, "worldMap": -1},
                 3: {"posX": 2, "posY": 3, "worldMap": -1},
                 4: {"posX": 7, "posY": 7, "worldMap": 1}}
    interactives = {1: [(10, 100), (10, 200)], 2: [(10, 5)], 3: [(10, 6)], 4: [(30, 1), (31, 1)], 9: [(10, 1)]}
    assign = {10: (303, "media"), 31: (400, "pez")}
    jobs = [{"id": 2, "nameId": 1}, {"id": 36, "nameId": 2}]
    items = {303: {"nameId": 10, "iconId": 77}, 400: {"nameId": 11, "iconId": 78}}
    job_of = {303: 2, 400: 36}
    hints = [{"categoryId": 4, "nameId": 21, "x": -25, "y": 36, "worldMapId": 1, "gfx": 411},
             {"categoryId": 4, "nameId": 21, "x": -20, "y": 30, "worldMapId": 1, "gfx": 411},
             {"categoryId": 4, "nameId": 21, "x": -10, "y": 30, "worldMapId": 1, "gfx": 407}]
    cats = [{"id": 4, "nameId": 20}, {"id": 5, "nameId": 20}]
    interactives[5] = [(31, 1)]   # un sitio de pesca con pez identificado y sin gráfico de zona
    maps_info[5] = {"posX": 9, "posY": 9, "worldMap": 1}
    return capas.construir(maps_info, interactives, assign, {30}, jobs, items, job_of, hints, cats, TEXTS.get, fish_job=36)


def test_construir_resources_and_underground():
    c = build()
    r = c["recursos"]["303"]
    assert r == {"nombre": "Madera de fresno", "icono": "iconos_juego/77.png", "confianza": "media",
                 "posiciones": {"1": [[0, 0], [2, 3, 1]]}}
    assert c["recursos"]["400"]["confianza"] == "alta"


def test_construir_jobs_fishing_and_markers():
    c = build()
    assert c["oficios"] == [{"id": 2, "nombre": "Leñador", "recursos": [303]},
                            {"id": 36, "nombre": "Pescador", "recursos": [400]}]
    # la zona de pesca incluye también los sitios cuyo pez se conoce, y va con el oficio de pescador
    assert c["pesca"] == {"nombre": "Zona de pesca", "oficio": 36, "posiciones": {"1": [[7, 7], [9, 9]]}}
    assert c["categorias"] == [{"id": 4, "nombre": "Varios", "icono": "iconos_juego/hint_411.png", "marcadores": {
        "1": [[-25, 36, "Arena", 411], [-20, 30, "Arena", 411], [-10, 30, "Arena", 407]]}}]


def _root(tmp_path):
    (tmp_path / "iconos.json").write_text(json.dumps({"carpeta_juego": str(tmp_path), "tipos": {}, "iconos": []}))
    return str(tmp_path)


def test_ensure_capas_regenerates_only_when_signature_changes(tmp_path, monkeypatch):
    root, calls, sig = _root(tmp_path), [], {"v": "a"}
    monkeypatch.setattr(capas, "firma", lambda content: {"x": sig["v"]})
    monkeypatch.setattr(capas, "_generar", lambda root, content, log: calls.append(1) or {"recursos": {}})
    assert capas.ensure_capas(root, lambda s: None)["firma"] == {"x": "a"}
    capas.ensure_capas(root, lambda s: None)
    assert len(calls) == 1
    sig["v"] = "b"
    capas.ensure_capas(root, lambda s: None)
    assert len(calls) == 2
    (tmp_path / "cache" / "capas.json").write_text("{roto")
    capas.ensure_capas(root, lambda s: None)
    assert len(calls) == 3


def test_ensure_capas_regenerates_when_not_an_object_or_icons_missing(tmp_path, monkeypatch):
    root, calls = _root(tmp_path), []
    monkeypatch.setattr(capas, "firma", lambda content: {"x": 1})
    def gen(root, content, log):
        calls.append(1)
        os.makedirs(os.path.join(root, "cache", "iconos_juego"), exist_ok=True)
        open(os.path.join(root, "cache", "iconos_juego", "9.png"), "wb").close()
        return {"recursos": {"1": {"icono": "iconos_juego/9.png"}}}
    monkeypatch.setattr(capas, "_generar", gen)
    capas.ensure_capas(root, lambda s: None)
    capas.ensure_capas(root, lambda s: None)
    assert len(calls) == 1
    os.remove(tmp_path / "cache" / "iconos_juego" / "9.png")
    capas.ensure_capas(root, lambda s: None)
    assert len(calls) == 2
    (tmp_path / "cache" / "capas.json").write_text("null")
    capas.ensure_capas(root, lambda s: None)
    assert len(calls) == 3


def test_firma_includes_texts(tmp_path):
    for folder in capas.HASHED:
        os.makedirs(tmp_path / folder, exist_ok=True)
        (tmp_path / folder / "catalog_1.0.hash").write_text("h")
    (tmp_path / "I18n").mkdir()
    (tmp_path / ".." / "aa").mkdir(exist_ok=True)
    (tmp_path / ".." / "aa" / "catalog.hash").write_text("h")
    (tmp_path / "I18n" / "es.bin").write_bytes(b"uno")
    a = capas.firma(str(tmp_path))
    (tmp_path / "I18n" / "es.bin").write_bytes(b"dos")
    assert capas.firma(str(tmp_path)) != a
