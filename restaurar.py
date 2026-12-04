"""Devuelve los archivos originales del mapamundi al juego (deshace parchear.py)."""
import os, sys, json, shutil, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(HERE, "iconos.json"), encoding="utf-8"))
wm = os.path.join(cfg["carpeta_juego"], "Dofus_Data", "StreamingAssets", "Content", "Picto", "Worldmaps")
backup = os.path.join(HERE, "copia_original")

if "Dofus.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq Dofus.exe"], capture_output=True, text=True).stdout:
    sys.exit("Dofus esta abierto. Cierralo y vuelve a ejecutar.")
for name in ("worldmap_assets_.bundle", "catalog_1.0.bin"):
    src = os.path.join(backup, name)
    if not os.path.exists(src):
        sys.exit(f"No hay copia de {name}; usa 'Reparar' en el launcher de Ankama.")
    shutil.copy2(src, os.path.join(wm, name))
state = os.path.join(HERE, "estado.json")
if os.path.exists(state):
    s = json.load(open(state))
    s.pop("parcheado_sha", None)
    json.dump(s, open(state, "w"), indent=2)
print("Originales restaurados.")
