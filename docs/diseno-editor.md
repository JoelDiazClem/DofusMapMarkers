# Editor de iconos del mapa — diseño

## Para qué
Colocar iconos propios en el minimapa/mapamundi de Dofus 3 sin editar JSON a mano:
ver el mapa, hacer clic en una casilla [x,y] y elegir un tipo de icono de una lista.
Los iconos se aplican al juego con el parcheador que ya existe (`parchear.py`).

## Objetivos
- Ver el mismo mapa que el juego (mismas imágenes), con zoom (rueda) y arrastre.
- Al pasar el ratón, ver la casilla [x,y]; al hacer clic, panel con:
  - los iconos ya puestos en esa casilla (con botón para quitarlos),
  - la lista de tipos para añadir uno.
- Tipos de icono editables: nombre, forma (círculo, estrella, cuadrado, rombo),
  color, texto (1–2 letras), tamaño, o una imagen PNG propia en lugar de la forma.
  Cambiar un tipo cambia todos sus iconos.
- Varios iconos por casilla.
- Selector de mapamundi (el principal por defecto).
- Botón «Aplicar al juego» que ejecuta el parcheo y muestra el resultado
  (avisa si Dofus está abierto).
- Los iconos se dibujan en el editor igual que en el juego.

## Fuera de alcance
- Overlay sobre el juego, cambios en caliente, lectura de coordenadas de pantalla.
- Cualquier cosa que toque el juego mientras está abierto.

## Enfoques considerados
1. **Página web local servida por Python** — elegido. Mapa fluido y UI cómoda
   en el navegador; el servidor lee/escribe archivos y lanza el parcheo.
2. Ventana tkinter — descartado: pan/zoom de un mapa de 10000×9664 px torpe y UI pobre.
3. Página publicada en claude.ai — descartado: no puede tocar archivos locales ni lanzar el parcheo.

## Diseño
**Datos (`iconos.json`)** — nuevo formato, compatible hacia atrás:
```json
{
  "carpeta_juego": "...",
  "tamano_por_defecto": 26,
  "tipos": {
    "t1": { "nombre": "Fresno", "forma": "circulo", "color": "#2e9e44", "texto": "F" }
  },
  "iconos": [ { "x": 5, "y": -18, "mapa": 1, "tipo": "t1" } ]
}
```
Un icono es solo `{x, y, mapa, tipo}` (más una `nota` opcional); su aspecto es el de su tipo.
Al cargar, una configuración antigua se convierte sin perder nada: un icono con estilo propio
pasa a un tipo con ese estilo (o a una «variante» de su tipo si ya tenía uno), y sus notas se conservan.

**Imágenes del mapa** — se extraen una vez de `copia_original/` a `cache/tiles/<mapa>/<zoom>/<n>.jpg`
(se regeneran si la copia original cambia tras una actualización del juego).

**Servidor** (`editor.py`, solo librería estándar + lo que ya usa `parchear.py`),
en `127.0.0.1:8765`:
- `GET /` → la página; `GET /tiles/...` → imágenes del mapa.
- `GET /api/datos` → configuración + metadatos de mapamundis (origen, tamaño de casilla, zooms).
- `PUT /api/datos` → guarda `iconos.json` (la página guarda tras cada cambio).
- `GET /api/icono.png?...` → icono renderizado con la misma función que el parcheo.
- `POST /api/aplicar` → ejecuta el parcheo y devuelve el registro.

**Página** (`editor/index.html`, JS sin dependencias): mapa en canvas por teselas
(elige el zoom de imagen según la escala), rejilla de casillas al pasar el ratón,
panel lateral de casilla y editor de tipos. Borrar un tipo en uso pide confirmación y
quita sus iconos.

**Arranque** — `editor.bat`: lanza el servidor y abre el navegador.

## Decisiones mías (revisables)
- Puerto 8765, solo accesible desde tu PC.
- Imágenes PNG propias: se eligen de la carpeta `imagenes/` de la herramienta.
- Guardado automático en cada cambio (sin botón «Guardar»).

> Desde el diseño del panel único (`docs/diseno-panel-unico.md`) ya no hay tipos ni pestañas: cada marcador tiene su propio aspecto y el editor es un solo panel.
