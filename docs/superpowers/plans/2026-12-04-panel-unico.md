# Panel único y marcadores por casilla — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quitar los tipos: cada marcador vive en su casilla con su propio aspecto (cualquier carácter ASCII, con o sin fondo), las capas pueden tener aspecto propio, y el editor pasa a un panel único (casilla, capas del juego, marcadores personalizados).

**Architecture:** `comun.py` cambia el modelo (migración tipos → aspecto por icono, `estilos_capas`), `render_icon` añade `forma: ninguna` y `cell_entries`/`layer_style` aplican visibilidad y aspectos de capa. `parchear.py` y `editor.py` se ajustan a esas firmas. `editor/index.html` se reorganiza en un panel sin pestañas.

**Tech Stack:** Python 3.12 (Pillow, UnityPy), pytest, JS sin dependencias, Playwright + Edge.

**Spec:** `docs/diseno-panel-unico.md` (y `docs/diseno-capas.md` para capas y cuadrícula).

## Global Constraints

- Migración sin pérdida salvo lo que el spec descarta (tipos sin icono). Formatos anteriores (estilo por icono sin `tipo`, iconos con `tipo`) siguen cargando.
- Claves de aspecto: `forma` (`ninguna`, `circulo`, `cuadrado`, `rombo`, `estrella`), `color`, `texto`, `tamano`, `imagen`, y `juego` solo en aspectos de capas de recurso.
- Editor: `texto` hasta 2 caracteres de `!` a `~`; el servidor solo exige que sea cadena.
- Tamaño propio solo con el icono solo en su casilla; cuadrícula sin cambios.
- `comun.py` solo depende de Pillow. Textos en español. Antislop durante y después. No tocar el juego con Dofus abierto; nada de «Aplicar» contra el juego real sin que lo pida el usuario.
- Commits con las líneas `Co-Authored-By` / `Claude-Session` de la sesión.

## Review Focus

1. `iconos.json` del usuario real (2 iconos con tipo) → tras cargar, mismos nombres y aspecto, encendidos, sin `tipos`. (Tarea 1)
2. Icono con `tipo` inexistente → llega con `visible: false` y no se pinta ni se dibuja. (Tareas 1 y 2)
3. `forma: ninguna` sin `texto` ni `imagen` → el editor no deja guardarlo así; si llega por otro lado, el parcheo lo omite con aviso. (Tareas 2 y 4)
4. Aspecto de capa de recurso con `{"juego": true, "tamano": 40}` → icono del juego a 40 px; «Restablecer» borra la clave. (Tareas 2 y 4)
5. Carácter no ASCII tecleado en el editor → mensaje y no se guarda; un texto antiguo con «Ñ» se sigue dibujando. (Tareas 1 y 4)

---

### Task 1: Modelo sin tipos

**Files:** Modify `comun.py` (`migrate_config`, `check_shape`, `validate_config`, borrar `_new_type_id`, `_type_for_style`, `resolve_style`; nueva `icon_style`). Test `tests/test_comun.py` (reescribir los tests de tipos).

**Interfaces — Produces:**
- Icono: `{x, y, mapa, nombre: str, visible: bool, forma?, color?, texto?, tamano?, imagen?, nota?}`.
- `cfg["estilos_capas"]: dict[str, dict]`, siempre presente tras `load_config`; `cfg` ya no tiene `tipos`.
- `icon_style(icon: dict) -> dict` — claves de aspecto del icono (`STYLE_KEYS`).
- `STYLE_KEYS = ("forma", "color", "texto", "tamano", "imagen")`.

- [ ] **Step 1: tests que fallan**
  - `test_migrate_types_into_icons`: config con `tipos` `t1` (`{"nombre": "Zaap", "forma": "circulo", "color": "#e8302a", "texto": "Z"}`), un icono `tipo: t1` con `nota: "x"`, uno con `tipo: "borrado"`, y un tipo `t9` sin iconos → icono 1 `{"x","y","mapa","nombre": "Zaap", "visible": True, "forma": "circulo", "color": "#e8302a", "texto": "Z", "nota": "x"}`; icono 2 `nombre == "Marcador"`, `visible is False`, `forma/color` de `DEFAULT_STYLE`; `"tipos" not in cfg`; `cfg["estilos_capas"] == {}`.
  - `test_migrate_icon_style_overrides_type`: icono con `tipo: t1` y `color: "#00ff00"` → `color == "#00ff00"`, `texto == "Z"`.
  - `test_migrate_oldest_format_keeps_icon_style`: icono sin `tipo` con `forma: "estrella"` → igual, `nombre == "Marcador"`, `visible is True`.
  - `test_migrate_is_idempotent`: migrar dos veces → la segunda devuelve False.
  - `test_validate_new_model`: `visible: "si"` → ValueError con «visible»; `estilos_capas: []` → ValueError con «estilos_capas»; `tamano: "x"` en un icono → ValueError; texto `"ÑÑÑ"` válido.
  - `test_real_config_migrates`: el `iconos.json` del repo (leído con `C.read_json`) migra a 2 iconos encendidos con nombres `prueba: zaap de Astrub` y `prueba: [0,0]`.
- [ ] **Step 2:** `python -m pytest tests/test_comun.py -q` → FAIL.
- [ ] **Step 3:** implementar. Orden en `migrate_config`: `estilo = {**DEFAULT_STYLE si no hay tipo ni estilo propio, **aspecto del tipo, **claves de aspecto del icono}`; `nombre` = el del icono si ya tiene, si no el del tipo, si no «Marcador»; `visible` = existente, o False si tenía `tipo` inexistente, o True. Borrar `tipo` y `tipos`.
- [ ] **Step 4:** `python -m pytest -q` → solo fallan los tests de dibujo, parcheo y editor que usan tipos (se arreglan en Tareas 2–3); los de `test_comun.py` de esta tarea PASS.
- [ ] **Step 5:** commit `feat: marcadores con aspecto propio, sin tipos`.

### Task 2: Dibujo: carácter sin fondo, visibilidad y aspecto de capas

**Files:** Modify `comun.py` (`render_icon`, `layer_style`, `cell_entries`), `parchear.py` (`draw_icons`). Tests `tests/test_comun.py`, `tests/test_parchear.py`.

**Interfaces:**
- Consumes: modelo de la Tarea 1.
- Produces:
  - `render_icon(style, size, img_dir, game_dir=None)` con `forma == "ninguna"`: texto en `color`, trazo oscuro (`stroke_width` ≈ 12 % del lado, `stroke_fill` #141414); sin texto ni imagen → None.
  - `default_layer_style(key, capas) -> dict | None` (lo que hoy es `layer_style`).
  - `layer_style(key, capas, overrides=None) -> dict | None` — `None` si la capa no existe; si `overrides[key]` existe: para recurso con `juego: True` → `{**default, **override}` (mantiene `imagen`); en otro caso el override tal cual.
  - `cell_entries(cfg, capas, wm_id)`: iconos con `visible` False fuera; estilo del icono = `icon_style(icon)`, `tamano` = `icon.get("tamano")`, `nombre` = `icon["nombre"]`; capas con `layer_style(key, capas, cfg.get("estilos_capas"))`, `tamano` = el del aspecto de la capa si lo tiene.
  - `draw_icons`: el aviso previo pasa a «icono en [x,y] omitido (su mapa ya no existe)» solo para mapas inexistentes.

- [ ] **Step 1: tests que fallan**
  - `test_render_char_without_background`: `{"forma": "ninguna", "texto": "7", "color": "#00ff00"}` a 40 px → algún píxel verde puro y algún píxel oscuro (<40 por canal) en el contorno; esquinas transparentes. `{"forma": "ninguna", "color": "#fff"}` → None.
  - `test_all_ascii_render`: cada carácter de `!` a `~` con `forma: ninguna` → imagen con al menos un píxel opaco.
  - `test_cell_entries_skips_hidden_markers_and_uses_own_style`: icono apagado ausente; encendido con `tamano: 40` → entrada `tamano == 40`, `nombre` del icono.
  - `test_layer_style_overrides`: con `CAPAS` de los tests actuales: `overrides {"recurso:303": {"juego": True, "tamano": 40}}` → `{"imagen": "9.png", "juego": True, "tamano": 40}`; `{"pesca": {"forma": "ninguna", "texto": "~", "color": "#00f"}}` → ese dict; clave inexistente con override → None; y `cell_entries` usa `tamano: 40` para la capa.
  - Adaptar los tests existentes de `test_parchear.py` y `test_comun.py` que construyen configs con `tipos` al nuevo modelo (mismas aserciones de píxeles y recuentos); el de iconos omitidos espera ahora 2 avisos: mapa 99 y color no válido (el de tipo borrado llega apagado).
- [ ] **Step 2:** `python -m pytest tests/test_comun.py tests/test_parchear.py -q` → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** `python -m pytest tests/test_comun.py tests/test_parchear.py -q` → PASS.
- [ ] **Step 5:** commit `feat: iconos de carácter sin fondo y aspecto de capas`.

### Task 3: API del editor

**Files:** Modify `editor.py`. Test `tests/test_editor.py` (`CFG` al nuevo modelo).

**Interfaces — Produces:**
- `GET /api/capas` → `{"capas", "estilos"}` donde `estilos` son los **por defecto** (`default_layer_style`); el editor aplica `config.estilos_capas` por encima con la misma regla que `layer_style`.
- `GET /api/icono.png` pasa `game_dir = cache/iconos_juego` a `render_icon` (aspectos de recurso con `juego`); `_render_image` ya limita a nombres de archivo sin ruta.
- PUT guarda `estilos_capas` y los iconos nuevos.

- [ ] **Step 1: tests que fallan:** `test_icono_game_icon_resized` (PNG 4×4 rojo en `cache/iconos_juego/9.png`; `estilo={"imagen":"9.png","juego":true}`, `tamano=40` → PNG 40×40 con píxel central rojo); `test_icono_game_icon_traversal` (`imagen: "../iconos.json"` → PNG 1×1); `test_put_keeps_layer_styles`; los tests actuales con `CFG` nuevo siguen pasando.
- [ ] **Step 2:** FAIL. **Step 3:** implementar. **Step 4:** `python -m pytest -q` → PASS (suite completa).
- [ ] **Step 5:** commit `feat: API del editor sin tipos`.

### Task 4: Panel único en el editor

**Files:** Modify `editor/index.html`. Browser test `scratchpad/uitest_panel.py`.

**Interfaces — Consumes:** `/api/datos` (nuevo modelo), `/api/capas` (estilos por defecto), `/api/icono.png`.

Comportamiento (spec, sección Editor):
- Sin pestañas. `<aside>` con tres secciones con `<h2>`: «Casilla [x, y]» (solo con casilla elegida), «Capas del juego», «Marcadores personalizados».
- Casilla: marcadores de la casilla (casilla de encendido, vista previa, nombre, «Editar», «Copiar a otra casilla», «Quitar»), «En las capas», botón «Nuevo marcador aquí» (crea `{nombre: "Marcador", visible: true, forma: "circulo", color: "#e8302a", texto: "", tamano: tamano_por_defecto}` y abre su ficha).
- Ficha (un solo componente para marcador y capa): Nombre (solo marcador), Fondo (`<select>`: Ninguno, Círculo, Cuadrado, Rombo, Estrella, Imagen propia, e Icono del juego solo para recursos), Imagen (si Fondo = imagen), Carácter (`maxlength=2`; si no es `^[!-~]{0,2}$` → mensaje junto al campo, no se guarda), Color, Tamaño (rango), vista previa; para capas «Restablecer». Fondo «Ninguno» sin carácter → mensaje y no se guarda.
- Capas del juego: la lista actual con un botón «Aspecto» por capa (abre la ficha debajo de la fila). El icono de cada fila usa el aspecto efectivo.
- Marcadores personalizados: todos los iconos, ordenados por mapa y nombre: casilla de encendido, vista previa, nombre, `[x, y]` (y el mapa si no es el 1), «Editar» (cambia de mapa si hace falta, centra y selecciona la casilla, abre la ficha).
- Copiar: estado `copiando`; barra de estado «Elige la casilla de destino (Escape cancela)»; clic o flechas + Intro crean la copia en esa casilla; Escape cancela.
- Dibujo: iconos apagados fuera; tamaño y estilo efectivos como `cell_entries`.

- [ ] **Step 1:** escribir `uitest_panel.py` (copia y restaura `iconos.json`): no hay `[role=tab]`; existen las tres secciones; elegir casilla → «Nuevo marcador aquí» → escribir «7», Fondo Ninguno → `iconos.json` tiene el icono con `texto: "7"`, `forma: "ninguna"`; escribir «Ñ» → mensaje visible y el archivo no cambia; Fondo Ninguno con carácter vacío → mensaje; apagar en la lista → `visible: false` y el canvas no pinta su píxel; «Copiar a otra casilla» + flecha derecha + Intro → dos iconos iguales en casillas contiguas; «Aspecto» del fresno → Fondo Ninguno, carácter F → `estilos_capas["recurso:<id>"]` guardado; «Restablecer» lo borra; «Editar» en la lista selecciona su casilla; sin errores de consola; 390 px sin scroll horizontal y controles ≥ 44 px.
- [ ] **Step 2:** ejecutarlo con el editor actual → FAIL.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** ejecutarlo → PASS; revisar capturas.
- [ ] **Step 5:** commit `feat: panel único con casilla, capas y marcadores`.

### Task 5: Cierre

- [ ] `python -m pytest -q` → PASS; `python parchear.py --vista-previa` con un marcador «7» sin fondo y un aspecto de capa (copia de `iconos.json`, restaurada después) → mirar la tesela.
- [ ] Auditoría antislop (después) en `anti-slop/audit-004-2026-12-04.md`; aplicar lo que salga.
- [ ] Revisión final (reviewer opus + thermos); arreglar lo que salga.
- [ ] Actualizar `docs/diseno-editor.md` con una línea que remita a `diseno-panel-unico.md` (los tipos ya no existen).
