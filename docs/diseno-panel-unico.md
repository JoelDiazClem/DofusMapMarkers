# Panel único y marcadores por casilla — diseño

## Para qué
El usuario no ve sentido a la pestaña «Tipos»: quiere poner un marcador directamente en la casilla y elegir allí su
aspecto. Quiere que cualquier icono del mapa (los suyos y los de las capas) pueda ser cualquier número, letra o
símbolo ASCII, no solo 4 formas. Y quiere un solo panel: arriba la lista de capas del juego, debajo todos sus
marcadores personalizados.

## Objetivos
- Sin tipos. Cada marcador vive en su casilla con su propio aspecto (decisión del usuario: «uno por casilla»).
  Para repetirlo en otra casilla: «Copiar a otra casilla».
- Aspecto de un icono («ficha»), igual para marcadores propios y para capas:
  - **Fondo**: ninguno, círculo, cuadrado, rombo, estrella, imagen propia (carpeta `imagenes`, como ahora) y,
    solo para recursos, «icono del juego» (el de por defecto).
  - **Carácter**: 0, 1 o 2 caracteres ASCII imprimibles (`!` a `~`, 94 caracteres). Con fondo «ninguno» es obligatorio.
  - **Color** y **tamaño** (8–128 px, por defecto `tamano_por_defecto`).
- Capas configurables: cada capa (un recurso, la pesca, una categoría de marcadores) puede tener su propia ficha.
  Sin ficha, se ve como ahora (recursos: icono del objeto del juego; pesca y categorías: forma con letra).
  «Restablecer» vuelve a lo de por defecto.
- Panel único, sin pestañas:
  1. **Casilla** (solo con una casilla elegida): marcadores de la casilla (encender/apagar, editar, quitar),
     lo que hay de las capas en ella, y «Nuevo marcador aquí».
  2. **Capas del juego**: la lista actual (oficios, pesca, marcadores del mapa, ocultos), cada capa con «Aspecto».
  3. **Marcadores personalizados**: todos los creados, de todos los mapamundis, con casilla para encender o apagar
     cada uno, vista previa, nombre y coordenadas; «Editar» lleva el mapa a su casilla y abre su ficha.
- Un marcador apagado no se ve en el editor ni se pinta en el juego, pero se conserva.
- Lo que ya hay en `iconos.json` se convierte solo y sin perder nada.

## Fuera de alcance
- Marcadores reutilizables en varias casillas (descartado por el usuario).
- Caracteres fuera de ASCII (acentos, emojis): la fuente del parcheo no los garantiza.
- Cambiar la colocación en cuadrícula, la deducción de recursos o el parcheo de teselas.

## Enfoques
1. **Ampliar el editor y el modelo actuales** — elegido: misma página sin dependencias, mismo código de dibujo en
   editor y juego (`/api/icono.png` usa `render_icon`).
2. Rehacer el editor con un framework — descartado: obliga a instalar cosas y no cambia el resultado.
3. Mantener los tipos ocultos por debajo — descartado: deja una pieza invisible que condiciona todo.

## Modelo (`iconos.json`)
```json
{"carpeta_juego": "...", "tamano_por_defecto": 26,
 "iconos": [{"x": 5, "y": -18, "mapa": 1, "nombre": "zaap de Astrub", "visible": true,
             "forma": "circulo", "color": "#e8302a", "texto": "Z", "tamano": 26}],
 "capas": ["recurso:303"], "capas_ocultas": [],
 "estilos_capas": {"recurso:303": {"forma": "ninguna", "color": "#2fae5a", "texto": "F"}}}
```
- Claves de aspecto: `forma` (`ninguna`, `circulo`, `cuadrado`, `rombo`, `estrella`), `color`, `texto`, `tamano`,
  `imagen` (si hay imagen, manda sobre la forma, como ahora).
- Migración: cada icono con `tipo` recibe el aspecto y el nombre de su tipo y `visible: true`; si el tipo no existe
  (hoy no se dibuja), aspecto por defecto, nombre «Marcador» y `visible: false`, para que no reaparezca en el juego.
  La `nota` opcional se conserva tal cual. Los tipos que ningún icono usa se descartan (no tienen casilla). Se borra
  `tipos` y se añade `estilos_capas: {}`.
- Validación del servidor: `visible` booleano; `estilos_capas` objeto de claves de capa a aspectos; `texto` cadena.
  El límite de 2 caracteres ASCII lo aplica el editor al escribir: un `texto` antiguo más largo o con acentos se
  conserva y se dibuja como hasta ahora.
- `estilos_capas[clave]` es un aspecto completo que sustituye al de por defecto; para un recurso, «icono del juego»
  es `{"juego": true}` (más `tamano` si se cambia). No hay aspecto por oficio ni por grupo, solo por capa.

## Dibujo
- `render_icon` añade `forma: ninguna`: el carácter en su color, con un borde oscuro alrededor (trazo de la fuente)
  para leerse sobre cualquier zona del mapa. Con fondo, el carácter va en blanco o negro según el color (como ahora).
- El tamaño propio (de un marcador o de una capa) solo se usa cuando el icono está solo en su casilla; compartiendo
  casilla manda la cuadrícula, como ahora.
- `cell_entries`: los iconos propios apagados no cuentan; el estilo de una capa es su ficha si existe, si no el de
  por defecto (`layer_style`).
- El editor sigue pidiendo las imágenes a `/api/icono.png`, así que se ve igual que en el juego.

## Editor
- La ficha se abre dentro del panel (en la sección de la casilla o bajo la capa): Nombre (solo marcadores), Fondo,
  Carácter (campo de texto de 2; los caracteres no válidos se rechazan con un mensaje), Color, Tamaño, vista previa.
- «Copiar a otra casilla»: el siguiente clic (o flechas + Intro) en el mapa crea la copia; Escape cancela; un aviso
  en la barra de estado indica el modo.
- Guardado automático como ahora; accesible por teclado; móvil a 390 px con controles de 44 px.

## Decisiones mías (revisables)
- Hasta 2 caracteres por icono (para «12», «Zp»…), como el texto actual.
- La imagen propia sigue como un fondo más.
- Cada marcador lleva su tamaño, con el de por defecto al crearlo.
- La lista de marcadores personalizados se ordena por mapamundi y nombre.
- Un marcador apagado no se dibuja en el editor (en la lista sigue).
- Marcadores cuyo tipo ya no existía: llegan apagados. Tipos sin ningún marcador: se descartan.
- Un `texto` antiguo que no cumple la nueva regla se conserva; el límite solo se aplica al editar.
- El tamaño propio solo cuenta con el icono solo en su casilla; un aspecto de capa sustituye entero al de por defecto.
- El aspecto se configura por capa, no por oficio ni por grupo.
