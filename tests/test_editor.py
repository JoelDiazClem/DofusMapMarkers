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
import editor
import parchear as P

CFG = {
    "carpeta_juego": "C:/x",
    "tamano_por_defecto": 26,
    "tipos": {"t1": {"nombre": "Zaap", "forma": "circulo", "color": "#e8302a", "texto": "Z"}},
    "iconos": [{"x": 5, "y": -18, "mapa": 1, "tipo": "t1"}],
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
    assert d["config"]["tipos"]["t1"]["nombre"] == "Zaap"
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
    q = urllib.parse.urlencode({"estilo": json.dumps(CFG["tipos"]["t1"]), "tamano": 26})
    st, ct, body = req(url + "/api/icono.png?" + q)
    assert st == 200
    assert ct == "image/png"
    assert Image.open(io.BytesIO(body)).size == (26, 26)


def test_aplicar_refuses_when_running(server, monkeypatch):
    url, _ = server
    monkeypatch.setattr(P, "dofus_running", lambda: True)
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


def test_index(server):
    url, _ = server
    st, ct, body = req(url + "/")
    assert st == 200 and b"ok" in body
