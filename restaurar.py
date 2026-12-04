"""Devuelve los archivos originales del mapamundi al juego (deshace parchear.py)."""
import os
import sys

import comun as C


def main(root=C.HERE, log=print):
    """True si el juego queda con los originales (o ya lo estaba, o se ha actualizado)."""
    try:
        return _restaurar(root, log)
    except OSError as e:
        log(C.mensaje_oserror(e))
        return False


def _restaurar(root, log):
    if C.dofus_running():
        log("Dofus está abierto. Ciérralo y vuelve a intentarlo.")
        return False
    try:
        game = C.game_paths(C.load_config(root))
    except ValueError as e:
        log(str(e))
        return False
    backup = C.project_paths(root)["backup"]
    state = C.load_state(root)
    current = C.sha256(game["bundle"])

    if current == state.get("original_sha"):
        log("El juego ya tiene los archivos originales.")
        return True
    if current not in C.known_patched(state):
        crc = C.catalog_crc(C.read_bytes(game["catalog"]), os.path.getsize(game["bundle"]))
        if crc:
            log("El juego se ha actualizado desde el último parcheo: sus archivos ya son los originales "
                "nuevos y no hace falta restaurar nada.")
            return True
        log("Los archivos del juego están a medio parchear: restauro la copia.")

    for name in (C.BUNDLE_NAME, C.CATALOG_NAME):
        if not os.path.exists(os.path.join(backup, name)):
            log(f"No hay copia de {name}; usa «Reparar» en el launcher de Ankama.")
            return False
    # el catalogo va primero: si se corta, el bundle sigue parcheado y la proxima vez se termina
    for name, dst in ((C.CATALOG_NAME, game["catalog"]), (C.BUNDLE_NAME, game["bundle"])):
        C.write_bytes_atomic(dst, C.read_bytes(os.path.join(backup, name)))
    log("Originales restaurados.")
    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
