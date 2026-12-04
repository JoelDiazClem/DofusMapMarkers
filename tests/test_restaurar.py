import json
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import comun as C
import restaurar


@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    """Proyecto falso: juego con bundle/catalogo y copia de originales."""
    game = tmp_path / "juego"
    wm = game / "Dofus_Data" / "StreamingAssets" / "Content" / "Picto" / "Worldmaps"
    wm.mkdir(parents=True)
    root = tmp_path / "herramienta"
    (root / "copia_original").mkdir(parents=True)
    (root / "iconos.json").write_text(json.dumps({"carpeta_juego": str(game), "tipos": {}, "iconos": []}))
    orig, patched = b"ORIGINAL" * 10, b"PARCHEADO" * 10
    (root / "copia_original" / C.BUNDLE_NAME).write_bytes(orig)
    (root / "copia_original" / C.CATALOG_NAME).write_bytes(b"cat-original")
    sha = lambda b: __import__("hashlib").sha256(b).hexdigest()
    C.save_state(str(root), {"original_sha": sha(orig), "parcheado_sha": sha(patched)})
    monkeypatch.setattr(C, "dofus_running", lambda: False)
    return root, wm, orig, patched


def test_restores_when_game_is_patched(proyecto):
    root, wm, orig, patched = proyecto
    (wm / C.BUNDLE_NAME).write_bytes(patched)
    (wm / C.CATALOG_NAME).write_bytes(b"cat-parcheado")
    lines = []
    assert restaurar.main(str(root), lines.append) is True
    assert (wm / C.BUNDLE_NAME).read_bytes() == orig
    assert (wm / C.CATALOG_NAME).read_bytes() == b"cat-original"


def catalog_for(bundle, crc):
    return b"\x00" * 8 + struct.pack("<I", crc) + struct.pack("<I", len(bundle)) + b"\x00" * 8


def test_does_nothing_when_game_was_updated(proyecto):
    root, wm, orig, patched = proyecto
    (wm / C.BUNDLE_NAME).write_bytes(b"VERSION-NUEVA")
    (wm / C.CATALOG_NAME).write_bytes(catalog_for(b"VERSION-NUEVA", 0x1234))
    lines = []
    assert restaurar.main(str(root), lines.append) is True
    assert (wm / C.BUNDLE_NAME).read_bytes() == b"VERSION-NUEVA"
    assert any("actualizado" in l for l in lines)


def test_restores_half_patched_game(proyecto):
    """Bundle con hash desconocido y catalogo con CRC 0: parcheo interrumpido, hay que restaurar."""
    root, wm, orig, patched = proyecto
    (wm / C.BUNDLE_NAME).write_bytes(b"A-MEDIAS")
    (wm / C.CATALOG_NAME).write_bytes(catalog_for(b"A-MEDIAS", 0))
    assert restaurar.main(str(root), lambda s: None) is True
    assert (wm / C.BUNDLE_NAME).read_bytes() == orig


def test_already_original(proyecto):
    root, wm, orig, patched = proyecto
    (wm / C.BUNDLE_NAME).write_bytes(orig)
    (wm / C.CATALOG_NAME).write_bytes(b"cat-original")
    lines = []
    assert restaurar.main(str(root), lines.append) is True
    assert any("original" in l for l in lines)


def test_refuses_with_dofus_open(proyecto, monkeypatch):
    root, wm, orig, patched = proyecto
    (wm / C.BUNDLE_NAME).write_bytes(patched)
    monkeypatch.setattr(C, "dofus_running", lambda: True)
    lines = []
    assert restaurar.main(str(root), lines.append) is False
    assert (wm / C.BUNDLE_NAME).read_bytes() == patched


def test_interrupted_restore_finishes_on_second_run(proyecto, monkeypatch):
    root, wm, orig, patched = proyecto
    (wm / C.BUNDLE_NAME).write_bytes(patched)
    (wm / C.CATALOG_NAME).write_bytes(b"cat-parcheado")
    real = C.write_bytes_atomic
    calls = []

    def cut_after_first(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError(28, "No queda espacio", path)
        real(path, data)

    monkeypatch.setattr(C, "write_bytes_atomic", cut_after_first)
    assert restaurar.main(str(root), lambda s: None) is False
    monkeypatch.setattr(C, "write_bytes_atomic", real)
    lines = []
    assert restaurar.main(str(root), lines.append) is True
    assert (wm / C.BUNDLE_NAME).read_bytes() == orig
    assert (wm / C.CATALOG_NAME).read_bytes() == b"cat-original"
