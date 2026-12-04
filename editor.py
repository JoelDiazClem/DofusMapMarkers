"""Editor de iconos: servidor local en http://127.0.0.1:8765 (ver docs/diseno-editor.md)."""
import hashlib
import io
import json
import os
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

import comun as C

PORT = 8765
CAPAS_ESTADO = {"preparando": False, "error": None}   # lo actualiza el hilo que prepara las capas al arrancar
TYPES = {".html": "text/html; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png"}


def _safe_join(base, rel):
    """Ruta dentro de base, o None si intenta salir de ella (incluidas otras unidades)."""
    full = os.path.normpath(os.path.join(base, urllib.parse.unquote(rel)))
    try:
        inside = os.path.commonpath([os.path.abspath(base), os.path.abspath(full)]) == os.path.abspath(base)
    except ValueError:
        return None
    return full if inside else None


def make_server(root, port):
    pp = C.project_paths(root)
    config_path = pp["config"]
    apply_lock = threading.Lock()
    config_lock = threading.Lock()   # todas las lecturas y escrituras de iconos.json

    def version():
        return hashlib.sha1(C.read_bytes(config_path)).hexdigest()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _allowed(self):
            """Solo el propio editor: bloquea otras webs (CSRF) y DNS rebinding."""
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if self.headers.get("Host") not in hosts:
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in {"http://" + h for h in hosts}

        def _send(self, status, body, ctype="application/json; charset=utf-8", cache="no-store"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def _file(self, base, rel, cache="no-cache"):
            full = _safe_join(base, rel)
            if not full or not os.path.isfile(full):
                return self._send(404, {"error": "no encontrado"})
            ext = os.path.splitext(full)[1].lower()
            self._send(200, C.read_bytes(full), TYPES.get(ext, "application/octet-stream"), cache)

        def _capas(self):
            if CAPAS_ESTADO["preparando"]:
                return self._send(503, {"preparando": True,
                                        "error": "Preparando las capas de recursos (la primera vez tarda unos minutos)…"})
            if CAPAS_ESTADO["error"]:
                return self._send(503, {"error": CAPAS_ESTADO["error"]})
            try:
                capas = C.read_json(os.path.join(pp["cache"], "capas.json"))
                keys = ([f"recurso:{r}" for r in capas["recursos"]] + ["pesca"]
                        + [f"categoria:{c['id']}" for c in capas["categorias"]])
                estilos = {k: st for k in keys if (st := C.default_layer_style(k, capas))}   # el editor aplica estilos_capas
            except (OSError, ValueError, KeyError, TypeError):
                return self._send(503, {"error": "Las capas no están preparadas. Cierra el editor y vuelve a abrirlo."})
            self._send(200, {"capas": capas, "estilos": estilos})

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"null")

        def _datos(self):
            img_dir = pp["imagenes"]
            imgs = sorted(f for f in os.listdir(img_dir) if f.lower().endswith(".png")) if os.path.isdir(img_dir) else []
            try:
                with config_lock:
                    cfg, ver = C.load_config(root), version()
            except ValueError as e:
                return self._send(500, {"error": str(e)})
            try:
                worldmaps = C.read_json(os.path.join(pp["cache"], "worldmaps.json"))
            except (OSError, ValueError):
                return self._send(500, {"error": "Faltan los datos del mapa. Cierra el editor y vuelve a abrirlo."})
            self._send(200, {"config": cfg, "version": ver, "imagenes": imgs, "worldmaps": worldmaps,
                             "limites": {"tamano_min": C.MIN_SIZE, "tamano_max": C.MAX_SIZE}})

        def _icono(self, query):
            q = urllib.parse.parse_qs(query)
            try:
                style = json.loads(q.get("estilo", ["{}"])[0])
                size = int(q.get("tamano", [str(C.DEFAULT_SIZE)])[0])
                if not isinstance(style, dict):
                    raise ValueError("estilo")
            except (ValueError, TypeError):
                return self._send(400, {"error": "parámetros no válidos"})
            img = (C.render_icon(style, size, pp["imagenes"], os.path.join(pp["cache"], "iconos_juego"))
                   or Image.new("RGBA", (1, 1)))
            buf = io.BytesIO()
            img.save(buf, "PNG")
            # la URL cambia con el estilo, asi que el navegador puede guardarla
            self._send(200, buf.getvalue(), "image/png", "max-age=3600")

        def do_GET(self):
            if not self._allowed():
                return self._send(403, {"error": "prohibido"})
            u = urllib.parse.urlparse(self.path)
            if u.path in ("/", "/index.html"):
                return self._file(os.path.join(root, "editor"), "index.html")
            if u.path.startswith("/tiles/"):
                return self._file(os.path.join(pp["cache"], "tiles"), u.path[len("/tiles/"):])
            if u.path.startswith("/imagenes/"):
                return self._file(pp["imagenes"], u.path[len("/imagenes/"):])
            if u.path.startswith("/cache/iconos_juego/"):
                # los iconos de un objeto no cambian con el mismo nombre de archivo
                return self._file(os.path.join(pp["cache"], "iconos_juego"), u.path[len("/cache/iconos_juego/"):],
                                  "max-age=3600")
            if u.path == "/api/capas":
                return self._capas()
            if u.path == "/api/datos":
                return self._datos()
            if u.path == "/api/icono.png":
                return self._icono(u.query)
            self._send(404, {"error": "no encontrado"})

        def do_PUT(self):
            if not self._allowed():
                return self._send(403, {"error": "prohibido"})
            if self.path != "/api/datos":
                return self._send(404, {"error": "no encontrado"})
            try:
                cfg = self._body()
                C.validate_config(cfg)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            with config_lock:
                try:
                    current = C.read_json(config_path)
                except ValueError:
                    current = {}
                if "carpeta_juego" in current and cfg.get("carpeta_juego") != current["carpeta_juego"]:
                    return self._send(400, {"error": "la carpeta del juego no se cambia desde el editor"})
                expected = self.headers.get("If-Match")
                if expected is not None and expected != version():
                    return self._send(409, {"error": "Los datos han cambiado en otra pestaña o fuera del editor. "
                                                     "Recarga la página."})
                C.write_json_atomic(config_path, cfg)
                ver = version()
            self._send(200, {"ok": True, "version": ver})

        def do_POST(self):
            if not self._allowed():
                return self._send(403, {"error": "prohibido"})
            if self.path != "/api/aplicar":
                return self._send(404, {"error": "no encontrado"})
            if not apply_lock.acquire(blocking=False):
                return self._send(200, {"ok": False, "log": ["Ya se está aplicando, espera a que termine."]})
            lines = []
            try:
                import parchear  # carga UnityPy; solo hace falta al aplicar
                ok = parchear.ejecutar(root, log=lines.append, config_lock=config_lock)
            except Exception as e:  # el editor no debe caerse por un fallo inesperado del parcheo
                ok = False
                lines.append(f"Error inesperado: {e}")
            finally:
                apply_lock.release()
            self._send(200, {"ok": ok, "log": lines})

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False  # en Windows permitiria dos editores en el mismo puerto
        daemon_threads = True

    return Server(("127.0.0.1", port), Handler)


def _prepare_layers(root):
    try:
        import capas
        capas.ensure_capas(root)
    except Exception as e:  # sin capas el editor sigue sirviendo para los iconos propios
        msg = C.mensaje_oserror(e) if isinstance(e, OSError) else f"{type(e).__name__}: {e}"
        CAPAS_ESTADO["error"] = f"No puedo preparar las capas de recursos ({msg})."
        print(CAPAS_ESTADO["error"])
    finally:
        CAPAS_ESTADO["preparando"] = False


def main(root=C.HERE):
    url = f"http://127.0.0.1:{PORT}"
    try:
        srv = make_server(root, PORT)
    except OSError:
        print(f"El editor ya está abierto: {url}")
        webbrowser.open(url)
        return
    try:
        import teselas  # carga UnityPy; solo hace falta al arrancar
        teselas.ensure_tiles(root)
    except (C.Aborto, ValueError, OSError) as e:
        print("No puedo preparar el mapa:", C.mensaje_oserror(e) if isinstance(e, OSError) else e)
        input("Pulsa Intro para cerrar.")
        return
    # las capas se preparan con el editor ya en marcha: la primera vez tardan minutos
    CAPAS_ESTADO["preparando"] = True
    threading.Thread(target=_prepare_layers, args=(root,), daemon=True).start()
    print(f"Editor en {url}  (cierra esta ventana para salir)")
    webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
