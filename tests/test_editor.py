import io
import json
import os
import shutil
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import comun as C
import editor
import parchear as P

CFG = {
    "carpeta_juego": "C:/x",
    "tamano_por_defecto": 26,
    "iconos": [{"x": 5, "y": -18, "mapa": 1, "nombre": "Zaap", "visible": True,
                "forma": "circulo", "color": "#e8302a", "texto": "Z"}],
    "capas": [], "capas_ocultas": [], "estilos_capas": {},
}


@pytest.fixture
def server(tmp_path):
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "worldmaps.json").write_text(json.dumps({"1": {"id": 1}}))
    (tmp_path / "iconos.json").write_text(json.dumps(CFG))
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "index.html").write_text("<html>ok</html>")
    srv = editor.make_server(str(tmp_path), 0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", tmp_path
    srv.shutdown()
    srv.server_close()


def req(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.headers.get("Content-Type"), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, None, e.read()


def test_get_datos(server):
    url, _ = server
    st, ct, body = req(url + "/api/datos")
    assert st == 200
    d = json.loads(body)
    assert d["config"]["iconos"][0]["nombre"] == "Zaap" and "tipos" not in d["config"]
    assert "1" in d["worldmaps"]
    assert d["imagenes"] == []


def test_put_datos_atomic(server):
    url, root = server
    new = dict(CFG, iconos=[])
    st, _, _ = req(url + "/api/datos", "PUT", new)
    assert st == 200
    assert json.loads((root / "iconos.json").read_text(encoding="utf-8"))["iconos"] == []
    st, _, _ = req(url + "/api/datos", "PUT", {})
    assert st == 400
    assert json.loads((root / "iconos.json").read_text(encoding="utf-8"))["iconos"] == []


def test_icono_png(server):
    url, _ = server
    q = urllib.parse.urlencode({"estilo": json.dumps(C.icon_style(CFG["iconos"][0])), "tamano": 26})
    st, ct, body = req(url + "/api/icono.png?" + q)
    assert st == 200
    assert ct == "image/png"
    assert Image.open(io.BytesIO(body)).size == (26, 26)


def test_aplicar_refuses_when_running(server, monkeypatch):
    url, _ = server
    monkeypatch.setattr(C, "dofus_running", lambda: True)
    st, _, body = req(url + "/api/aplicar", "POST", {})
    d = json.loads(body)
    assert d["ok"] is False
    assert any("Dofus" in line for line in d["log"])


def test_path_traversal(server):
    url, _ = server
    st, _, _ = req(url + "/tiles/../iconos.json")
    assert st == 404
    st, _, _ = req(url + "/tiles/..%2Ficonos.json")
    assert st == 404


def raw(url, method="GET", body=None, headers=None):
    data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None


# --- Fix 1: solo accesible desde el propio editor
def test_foreign_host_rejected(server):
    url, _ = server
    st, _ = raw(url + "/api/datos", headers={"Host": "evil.example:8765"})
    assert st == 403


def test_foreign_origin_cannot_apply(server, monkeypatch):
    url, _ = server
    called = []
    monkeypatch.setattr(P, "ejecutar", lambda *a, **k: called.append(1) or True)
    st, _ = raw(url + "/api/aplicar", "POST", b"", {"Origin": "http://evil.example"})
    assert st == 403
    assert called == []


def test_foreign_origin_cannot_put(server):
    url, root = server
    st, _ = raw(url + "/api/datos", "PUT", dict(CFG, iconos=[]),
                {"Origin": "http://evil.example", "Content-Type": "application/json"})
    assert st == 403
    assert json.loads((root / "iconos.json").read_text(encoding="utf-8"))["iconos"] != []


def test_put_cannot_change_game_folder(server):
    url, root = server
    st, _ = raw(url + "/api/datos", "PUT", dict(CFG, carpeta_juego="C:/Windows"),
                {"Content-Type": "application/json"})
    assert st == 400
    assert json.loads((root / "iconos.json").read_text(encoding="utf-8"))["carpeta_juego"] == "C:/x"


# --- Fix 2: varias pestañas / guardados simultáneos
def test_put_stale_version_409(server):
    url, root = server
    st, d = raw(url + "/api/datos")
    v = d["version"]
    st, d2 = raw(url + "/api/datos", "PUT", dict(CFG, iconos=[]),
                 {"Content-Type": "application/json", "If-Match": v})
    assert st == 200 and d2["version"] != v
    st, _ = raw(url + "/api/datos", "PUT", CFG, {"Content-Type": "application/json", "If-Match": v})
    assert st == 409
    assert json.loads((root / "iconos.json").read_text(encoding="utf-8"))["iconos"] == []


def test_concurrent_puts_leave_valid_json(server):
    url, root = server
    big = dict(CFG, iconos=[{"x": i, "y": -i, "mapa": 1, "tipo": "t1"} for i in range(3000)])
    errs = []

    def put(n):
        try:
            raw(url + "/api/datos", "PUT", dict(big, tamano_por_defecto=n), {"Content-Type": "application/json"})
        except Exception as e:  # noqa
            errs.append(e)

    ths = [threading.Thread(target=put, args=(n,)) for n in range(12)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    d = json.loads((root / "iconos.json").read_text(encoding="utf-8"))
    assert len(d["iconos"]) == 3000
    assert not [f for f in os.listdir(root) if f.endswith(".tmp")]


# --- Fix 3: iconos.json roto
def test_datos_broken_json_reports_error(server):
    url, root = server
    (root / "iconos.json").write_text("{ esto no es json")
    st, d = raw(url + "/api/datos")
    assert st == 500
    assert "iconos.json" in d["error"]


def test_index(server):
    url, _ = server
    st, ct, body = req(url + "/")
    assert st == 200 and b"ok" in body


# --- thermos: el editor usa su propia carpeta para todo
def test_aplicar_uses_editor_root(server, monkeypatch):
    url, root = server
    seen = {}

    def fake(root=None, preview=False, log=print, config_lock=None):
        seen.update(root=root, preview=preview, lock=config_lock)
        log("simulado")
        return True

    monkeypatch.setattr(P, "ejecutar", fake)
    st, d = raw(url + "/api/aplicar", "POST", b"")
    assert st == 200 and d["ok"] is True
    assert seen["root"] == str(root) and seen["preview"] is False and seen["lock"] is not None


def test_icono_uses_root_imagenes(server):
    url, root = server
    (root / "imagenes").mkdir()
    Image.new("RGBA", (4, 4), "red").save(root / "imagenes" / "mio.png")
    q = urllib.parse.urlencode({"estilo": json.dumps({"imagen": "mio.png"}), "tamano": 26})
    st, ct, body = req(url + "/api/icono.png?" + q)
    assert Image.open(io.BytesIO(body)).size == (26, 26)


def test_icono_bad_color_does_not_crash(server):
    url, _ = server
    q = urllib.parse.urlencode({"estilo": json.dumps({"color": "nada"}), "tamano": 26})
    st, ct, body = req(url + "/api/icono.png?" + q)
    assert st == 200 and ct == "image/png"


def test_page_and_tiles_not_cached(server):
    url, root = server
    (root / "cache" / "tiles" / "1" / "1").mkdir(parents=True)
    Image.new("RGB", (4, 4)).save(root / "cache" / "tiles" / "1" / "1" / "1.jpg")
    for path in ("/", "/tiles/1/1/1.jpg"):
        with urllib.request.urlopen(url + path) as r:
            assert r.headers["Cache-Control"] == "no-cache", path


def test_other_drive_path_is_404(server):
    url, _ = server
    st, _, _ = req(url + "/tiles/D:/x.jpg")
    assert st == 404


def test_icono_non_object_style_is_400(server):
    url, _ = server
    q = urllib.parse.urlencode({"estilo": "[1,2]", "tamano": 26})
    st, _, _ = req(url + "/api/icono.png?" + q)
    assert st == 400


def test_datos_without_cache_is_readable_error(server):
    url, root = server
    os.remove(root / "cache" / "worldmaps.json")
    st, d = raw(url + "/api/datos")
    assert st == 500 and "editor" in d["error"]


def test_datos_sends_size_limits(server):
    url, _ = server
    st, d = raw(url + "/api/datos")
    assert d["limites"] == {"tamano_min": C.MIN_SIZE, "tamano_max": C.MAX_SIZE}


CAPAS = {"oficios": [], "recursos": {"303": {"nombre": "Fresno", "icono": "iconos_juego/9.png", "confianza": "media",
                                             "posiciones": {"1": [[0, 0]]}}},
         "pesca": {"nombre": "Zona de pesca", "posiciones": {"1": [[0, 0]]}},
         "categorias": [{"id": 4, "nombre": "Varios", "marcadores": {}}], "firma": {"formato": 1}}


def test_capas_endpoint(server):
    url, root = server
    (root / "cache" / "capas.json").write_text(json.dumps(CAPAS), encoding="utf-8")
    st, ctype, body = req(url + "/api/capas")
    d = json.loads(body)
    assert st == 200 and d["capas"]["recursos"]["303"]["nombre"] == "Fresno"
    assert d["estilos"]["pesca"] == C.PESCA_STYLE
    assert d["estilos"]["recurso:303"] == {"imagen": "9.png", "juego": True}
    assert d["estilos"]["categoria:4"]["texto"] == "V"


def test_capas_missing_is_503_with_message(server):
    url, _ = server
    st, _, body = req(url + "/api/capas")
    assert st == 503 and "Cierra el editor" in json.loads(body)["error"]


def test_game_icon_served_and_traversal_blocked(server):
    url, root = server
    (root / "cache" / "iconos_juego").mkdir()
    Image.new("RGBA", (4, 4)).save(root / "cache" / "iconos_juego" / "9.png")
    with urllib.request.urlopen(url + "/cache/iconos_juego/9.png") as r:
        assert r.status == 200 and r.headers["Content-Type"] == "image/png"
    st, _, _ = req(url + "/cache/iconos_juego/..%2F..%2Ficonos.json")
    assert st == 404


def test_put_keeps_layers(server):
    url, root = server
    cfg = {**CFG, "capas": ["pesca", "recurso:303"], "capas_ocultas": ["recurso:650"]}
    st, _, _ = req(url + "/api/datos", "PUT", cfg)
    saved = json.loads((root / "iconos.json").read_text(encoding="utf-8"))
    assert st == 200 and saved["capas"] == ["pesca", "recurso:303"] and saved["capas_ocultas"] == ["recurso:650"]


def test_capas_while_preparing_or_failed(server):
    url, root = server
    srv_state = editor.CAPAS_ESTADO
    srv_state.update(preparando=True, error=None)
    try:
        st, _, body = req(url + "/api/capas")
        assert st == 503 and json.loads(body)["preparando"] is True
        srv_state.update(preparando=False, error="No puedo leer los mapas")
        st, _, body = req(url + "/api/capas")
        assert st == 503 and json.loads(body)["error"] == "No puedo leer los mapas"
    finally:
        srv_state.update(preparando=False, error=None)


def _game_icon(url, estilo, tamano=40):
    q = urllib.parse.urlencode({"estilo": json.dumps(estilo), "tamano": tamano})
    st, _, body = req(url + "/api/icono.png?" + q)
    return st, Image.open(io.BytesIO(body))


def test_icono_game_icon_resized(server):
    url, root = server
    (root / "cache" / "iconos_juego").mkdir()
    Image.new("RGBA", (4, 4), (255, 0, 0, 255)).save(root / "cache" / "iconos_juego" / "9.png")
    st, im = _game_icon(url, {"imagen": "9.png", "juego": True})
    assert st == 200 and im.size == (40, 40) and im.getpixel((20, 20))[:3] == (255, 0, 0)


def test_icono_game_icon_traversal(server):
    url, _ = server
    st, im = _game_icon(url, {"imagen": "../iconos.json", "juego": True})
    assert st == 200 and im.size == (1, 1)


def test_put_keeps_layer_styles(server):
    url, root = server
    cfg = {**CFG, "estilos_capas": {"pesca": {"forma": "ninguna", "texto": "~", "color": "#0000ff"}}}
    st, _, _ = req(url + "/api/datos", "PUT", cfg)
    assert st == 200
    assert json.loads((root / "iconos.json").read_text(encoding="utf-8"))["estilos_capas"] == cfg["estilos_capas"]
