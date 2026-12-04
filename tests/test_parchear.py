import json
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import comun as C
import parchear as P


def test_crc_offset_not_found_is_a_readable_error():
    with pytest.raises(C.Aborto):
        P.catalog_bundle_crc_offset(b"\x00" * 64, 123456)


def test_crc_offset_found():
    cat = b"\x00" * 8 + struct.pack("<I", 0xDEADBEEF) + struct.pack("<I", 562947146) + b"\x00" * 8
    assert P.catalog_bundle_crc_offset(cat, 562947146) == 8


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
