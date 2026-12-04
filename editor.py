"""Editor de iconos: servidor local en http://127.0.0.1:8765 (ver docs/diseno-editor.md)."""
import io, os, sys, json, threading, webbrowser, urllib.parse, warnings
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
warnings.filterwarnings("ignore")

from PIL import Image

import parchear as P

PORT = 8765
TYPES = {".html": "text/html; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png",
         ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def _safe_join(base, rel):
    """Ruta dentro de base, o None si intenta salir de ella."""
    rel = urllib.parse.unquote(rel)
    full = os.path.normpath(os.path.join(base, rel))
    if os.path.commonpath([os.path.abspath(base), os.path.abspath(full)]) != os.path.abspath(base):
        return None
    return full


def _valid_config(cfg):
    return (isinstance(cfg, dict) and isinstance(cfg.get("tipos"), dict)
            and isinstance(cfg.get("iconos"), list)
            and all(isinstance(i, dict) and isinstance(i.get("x"), int) and isinstance(i.get("y"), int)
                    for i in cfg["iconos"]))


def make_server(root, port):
    config_path = os.path.join(root, "iconos.json")
    apply_lock = threading.Lock()

    def read_config():
        cfg = json.load(open(config_path, encoding="utf-8"))
        if P.migrate_config(cfg):
            write_config(cfg)
        return cfg

    def write_config(cfg):
        tmp = config_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, status, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if ctype.startswith("application/json") else "max-age=3600")
            self.end_headers()
            self.wfile.write(body)

        def _file(self, base, rel):
            full = _safe_join(base, rel)
            if not full or not os.path.isfile(full):
                return self._send(404, {"error": "no encontrado"})
            ext = os.path.splitext(full)[1].lower()
            with open(full, "rb") as f:
                self._send(200, f.read(), TYPES.get(ext, "application/octet-stream"))

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"null")

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            p = u.path
            if p in ("/", "/index.html"):
                return self._file(os.path.join(root, "editor"), "index.html")
            if p.startswith("/tiles/"):
                return self._file(os.path.join(root, "cache", "tiles"), p[len("/tiles/"):])
            if p.startswith("/imagenes/"):
                return self._file(os.path.join(root, "imagenes"), p[len("/imagenes/"):])
            if p == "/api/datos":
                img_dir = os.path.join(root, "imagenes")
                imgs = sorted(f for f in os.listdir(img_dir) if f.lower().endswith(".png")) \
                    if os.path.isdir(img_dir) else []
                wm_path = os.path.join(root, "cache", "worldmaps.json")
                return self._send(200, {"config": read_config(),
                                        "worldmaps": json.load(open(wm_path)),
                                        "imagenes": imgs})
            if p == "/api/icono.png":
                q = urllib.parse.parse_qs(u.query)
                try:
                    style = json.loads(q.get("estilo", ["{}"])[0])
                    size = max(8, min(128, int(q.get("tamano", ["26"])[0])))
                except (ValueError, TypeError):
                    return self._send(400, {"error": "parametros"})
                img = P.render_icon(style, size) or Image.new("RGBA", (1, 1))
                buf = io.BytesIO()
                img.save(buf, "PNG")
                return self._send(200, buf.getvalue(), "image/png")
            self._send(404, {"error": "no encontrado"})

        def do_PUT(self):
            if self.path != "/api/datos":
                return self._send(404, {"error": "no encontrado"})
            try:
                cfg = self._body()
            except ValueError:
                return self._send(400, {"error": "JSON no valido"})
            if not _valid_config(cfg):
                return self._send(400, {"error": "faltan 'tipos' o 'iconos'"})
            write_config(cfg)
            self._send(200, {"ok": True})

        def do_POST(self):
            if self.path != "/api/aplicar":
                return self._send(404, {"error": "no encontrado"})
            lines = []
            if not apply_lock.acquire(blocking=False):
                return self._send(200, {"ok": False, "log": ["Ya se esta aplicando, espera a que termine."]})
            try:
                ok = P.aplicar(lines.append)
            except Exception as e:  # que el editor no se caiga por un fallo inesperado
                ok = False
                lines.append(f"Error inesperado: {e}")
            finally:
                apply_lock.release()
            self._send(200, {"ok": ok, "log": lines})

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False  # en Windows permitiria dos editores en el mismo puerto
        daemon_threads = True

    return Server(("127.0.0.1", port), Handler)


def main():
    import teselas
    url = f"http://127.0.0.1:{PORT}"
    try:
        srv = make_server(P.HERE, PORT)
    except OSError:
        print(f"El editor ya esta abierto: {url}")
        webbrowser.open(url)
        return
    teselas.ensure_tiles()
    print(f"Editor en {url}  (cierra esta ventana para salir)")
    webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
