# Editor de iconos del mapa — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Página web local para colocar iconos (por tipos editables) sobre el mapamundi de Dofus 3 y aplicarlos al juego con el parcheador existente.

**Architecture:** `parchear.py` pasa a exponer funciones reutilizables (estilos por tipo, migración, `aplicar()`); `teselas.py` extrae una vez las imágenes del mapa a `cache/`; `editor.py` es un servidor `http.server` en 127.0.0.1:8765 que sirve `editor/index.html` (JS sin dependencias, canvas) y una API JSON.

**Tech Stack:** Python 3.12 (stdlib http.server, UnityPy, Pillow, etcpak ya instalados), pytest, HTML/JS vanilla.

**Spec:** `docs/diseno-editor.md`

## Global Constraints
- Todo en la carpeta `C:\Users\19lil\Documents\dofus-iconos-minimapa`; textos de la UI en español.
- Servidor solo en `127.0.0.1`, puerto `8765`.
- Formato de `iconos.json`: `tipos` (dict id → `{nombre, forma, color, texto?, tamano?, imagen?}`), `iconos` (lista de `{x, y, mapa, tipo}`); los iconos con estilo propio (formato antiguo) siguen funcionando.
- Formas: `circulo`, `estrella`, `cuadrado`, `rombo`. Imágenes propias desde `imagenes/`.
- Nada toca el juego si `Dofus.exe` está abierto.
- Iconos en el editor renderizados con la misma `render_icon` que el parcheo.
- Guardado automático en cada cambio.
- Python se ejecuta con `python -P` (no `-I`: UnityPy está en site-packages de usuario).

## Review Focus
- Casillas con coordenadas negativas: clic en el mapa → casilla con `floor`, no truncado (test en Task 1 `test_pixel_to_cell_negative`).
- Borrar un tipo en uso: pide confirmación y quita sus iconos; un icono con tipo inexistente no rompe el parcheo (se omite con aviso) (test en Task 1 `test_resolve_style_missing_type`).
- «Aplicar» con Dofus abierto: mensaje claro, sin escribir nada (test en Task 3 `test_aplicar_refuses_when_running`).
- `iconos.json` a medio escribir si se cierra el servidor: escritura atómica (tmp + replace) (test en Task 3 `test_put_datos_atomic`).
- Imagen PNG propia que ya no existe: se omite con aviso, sin excepción (test en Task 1 `test_render_icon_missing_image`).

---

### Task 1: Núcleo reutilizable en `parchear.py`

**Files:**
- Modify: `parchear.py`
- Create: `tests/test_nucleo.py`, `.gitignore` (`copia_original/`, `cache/`, `vista_previa/`, `estado.json`, `__pycache__/`)

**Interfaces:**
- Produces:
  - `cell_center_px(wm: dict, x: int, y: int) -> tuple[float, float]` (zoom 1, centro de casilla: `origineX + (x+0.5)*mapWidth`).
  - `pixel_to_cell(wm: dict, px: float, py: float) -> tuple[int, int]` (inversa con `math.floor`).
  - `resolve_style(cfg: dict, icon: dict) -> dict | None` — estilo del tipo fusionado con los campos propios del icono; `None` si el tipo no existe.
  - `migrate_config(cfg: dict) -> bool` — en sitio: crea `tipos` si falta, convierte iconos con estilo propio en tipos (ids `t1`, `t2`…, `nombre` = `nota` o `"Tipo N"`; estilos idénticos comparten tipo), añade `mapa: 1` si falta; devuelve si cambió.
  - `render_icon(style: dict, size: int) -> Image | None` — `None` (y aviso) si `imagen` no existe.
  - `aplicar(log: Callable[[str], None] = print) -> bool` — el actual `main()` sin `--vista-previa`; devuelve `False` con mensaje si Dofus está abierto. `main()` llama a `aplicar` o a la vista previa.

- [ ] **Step 1:** `git init`, `.gitignore`, `python -m pip install --user pytest`, commit inicial de lo existente.
- [ ] **Step 2: Tests** en `tests/test_nucleo.py` (wm de prueba `{"origineX":6480,"origineY":4944,"mapWidth":69.5,"mapHeight":49.7}`):
  - `test_cell_center`: `cell_center_px(wm,5,-18) == (6480+5.5*69.5, 4944-17.5*49.7)`.
  - `test_pixel_to_cell_negative`: `pixel_to_cell(wm, *cell_center_px(wm,-30,-55)) == (-30,-55)` y `pixel_to_cell(wm, 6480-1, 4944-1) == (-1,-1)`.
  - `test_resolve_style`: tipo `{"forma":"rombo","color":"#000"}` + icono `{"tipo":"t1","tamano":30}` → `forma=="rombo"`, `tamano==30`.
  - `test_resolve_style_missing_type`: icono con `tipo:"nope"` → `None`.
  - `test_migrate_config`: los 2 iconos actuales → 2 tipos, iconos con `tipo` y `mapa==1`, sin campos de estilo; segunda llamada devuelve `False`.
  - `test_render_icon_missing_image`: `render_icon({"imagen":"no_existe.png"},26) is None`.
- [ ] **Step 3:** `python -P -m pytest tests -q` → FAIL.
- [ ] **Step 4:** Implementar; en el bucle de iconos usar `resolve_style` y saltar (con aviso en `log`) si `None` o `render_icon` devuelve `None`. `main()` llama a `migrate_config` y guarda si cambió.
- [ ] **Step 5:** Tests PASS; `python -P parchear.py --vista-previa` sigue generando las 7 teselas.
- [ ] **Step 6:** Commit `feat: núcleo reutilizable y tipos de icono`.

### Task 2: Extracción de teselas (`teselas.py`)

**Files:**
- Create: `teselas.py`

**Interfaces:**
- Consumes: `build_index`, `load_worldmaps`, `game_paths` de `parchear.py`.
- Produces: `ensure_tiles(log=print) -> str` — devuelve la ruta `cache/tiles`; si `cache/tiles/version.json` no coincide con `estado.json["original_sha"]`, re-extrae todo desde `copia_original/` a `cache/tiles/<mapa>/<zoom>/<n>.jpg` (JPEG calidad 88) y escribe `version.json`. También escribe `cache/worldmaps.json` (metadatos de `load_worldmaps`, con `cols` por zoom = `ceil(round(totalWidth*z)/1024)`). Zoom como texto igual que en el catálogo (`"1"`, `"0.75"`, `"0.2"`).

- [ ] **Step 1:** Implementar (decodificar con Pillow `bcn` 7 + flip, como en `parchear.get_tile`).
- [ ] **Step 2:** Verificar: `python -P teselas.py` → 1250 jpg en `cache/tiles`, `cache/worldmaps.json` con 40 mapas; segunda ejecución termina al instante sin re-extraer.
- [ ] **Step 3:** Commit `feat: extracción de teselas del mapa`.

### Task 3: Servidor (`editor.py`)

**Files:**
- Create: `editor.py`, `tests/test_editor.py`

**Interfaces:**
- Consumes: `migrate_config`, `render_icon`, `aplicar`, `dofus_running` (parchear), `ensure_tiles` (teselas).
- Produces (HTTP, JSON UTF-8):
  - `GET /` → `editor/index.html`; `GET /tiles/<mapa>/<zoom>/<n>.jpg`; `GET /imagenes/<f>`.
  - `GET /api/datos` → `{"config": <iconos.json>, "worldmaps": <cache/worldmaps.json>, "imagenes": [nombres .png en imagenes/]}`.
  - `PUT /api/datos` body = config completa → escritura atómica; 400 si no tiene `tipos`/`iconos`.
  - `GET /api/icono.png?estilo=<json urlencoded>&tamano=N` → PNG de `render_icon` (PNG transparente 1×1 si `None`).
  - `POST /api/aplicar` → `{"ok": bool, "log": [str]}`.
  - `make_server(root: str, port: int) -> ThreadingHTTPServer` (para tests; `root` = carpeta de la herramienta). `__main__`: `ensure_tiles`, servidor en 8765, abre navegador.
- [ ] **Step 1: Tests** (`make_server` sobre una copia temporal con `iconos.json` y `cache/worldmaps.json` falsos, puerto 0, hilo):
  - `test_get_datos`: 200, contiene `config.tipos`.
  - `test_put_datos_atomic`: PUT válido → archivo releído igual; PUT `{}` → 400 y archivo intacto.
  - `test_icono_png`: 200, `image/png`, se abre con Pillow con tamaño 26×26.
  - `test_aplicar_refuses_when_running`: con `parchear.dofus_running` parcheado a `True` → `ok == False` y `log` menciona "Dofus".
  - `test_path_traversal`: `GET /tiles/../iconos.json` → 404.
- [ ] **Step 2:** FAIL → implementar → PASS.
- [ ] **Step 3:** Commit `feat: servidor del editor`.

### Task 4: Página (`editor/index.html`)

**Files:**
- Create: `editor/index.html` (HTML+CSS+JS en un archivo)

**Interfaces:**
- Consumes: API de Task 3.

Comportamiento:
- Canvas a pantalla completa; arrastrar = mover; rueda = zoom centrado en el ratón (escala 0.1–2). Zoom de imagen = el menor de `wm.zoom` ≥ escala (o el mayor). Carga perezosa y caché de teselas.
- Al pasar el ratón: recuadro de la casilla y `[x,y]` en una etiqueta. Iconos dibujados con `/api/icono.png` en el centro de su casilla, tamaño fijo en pantalla (como en el juego).
- Clic → panel lateral: título `[x,y]`, iconos de la casilla (miniatura, nombre del tipo, botón «Quitar»), lista de tipos (clic = añadir).
- Pestaña «Tipos»: lista; crear/editar (nombre, forma `select`, color `input type=color`, texto máx. 2, tamaño 12–64, imagen `select` de `imagenes` o ninguna) con vista previa; borrar con `confirm` indicando cuántos iconos se quitarán.
- Selector de mapamundi (solo los con imágenes; por nombre `Mapa N`, el 1 por defecto).
- Botón «Aplicar al juego» → muestra el log en un cuadro; deshabilitado mientras corre.
- Cada cambio → `PUT /api/datos`; si falla, aviso visible.
- [ ] **Step 1:** Implementar.
- [ ] **Step 2:** Verificar en el navegador: el mapa se ve, la casilla bajo el ratón sobre Astrub muestra `[5,-18]` donde está la «Z», añadir/quitar/editar tipos persiste tras recargar.
- [ ] **Step 3:** Commit `feat: página del editor`.

### Task 5: Arranque

**Files:**
- Create: `editor.bat`

- [ ] **Step 1:** `editor.bat`: `cd /d "%~dp0"` y `python -P editor.py` (la ventana queda abierta con el log; cerrarla para el editor).
- [ ] **Step 2:** Verificar con doble clic: abre el navegador en `http://127.0.0.1:8765`.
- [ ] **Step 3:** Commit `feat: lanzador del editor`.
