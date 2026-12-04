# Capas de recursos y marcadores del juego — diseño

## Para qué
Poder ver en el minimapa (y en el mapamundi) dónde están los recursos que interesan en cada momento
—por ejemplo, todos los fresnos y el hierro— y los marcadores del propio mapamundi del juego
(zaaps, talleres, mazmorras…), activándolos y desactivándolos como capas desde el editor.
El usuario quiere los marcadores duplicados en el minimapa aunque ya estén en el mapamundi del juego.

## Objetivos
- Panel «Capas» en el editor con:
  - recursos agrupados por oficio (leñador, campesino, alquimista, minero, pescador…), una casilla por recurso
    y una casilla por oficio que activa/desactiva todos sus recursos;
  - marcadores del mapamundi agrupados por sus categorías del juego (12), una casilla por categoría.
- Las capas activas se ven en el mapa del editor al momento y se pintan en el juego al pulsar «Aplicar»,
  junto con los iconos propios del usuario.
- Icono de cada recurso: el icono del objeto en el juego (p. ej. la madera de fresno), igual en editor y juego.
- Un solo icono por casilla y capa, aunque haya varios recursos iguales en esa casilla.
- Varias capas en la misma casilla: iconos lado a lado (decisión del usuario), ver «Colocación».
- Recursos de mapas sin mapamundi (`worldMap = -1`, sobre todo minas, ~1 000 posiciones): se pintan en el
  mapamundi principal en sus coordenadas con una marca de «bajo tierra» (decisión del usuario).
- Un recurso «por confirmar» que el usuario vea mal identificado se puede **ocultar** desde el editor; se recuerda
  en `iconos.json` y sobrevive a las actualizaciones (decisión del usuario). Los ocultos se pueden recuperar.
- Recursos de confianza media marcados como «por confirmar» en el panel.
- Pesca: capa «Zona de pesca» (puntos sin pez conocido) más los peces que sí se identifican.
- Todo sale de los archivos del juego instalado. Nada de DofusDB (su licencia prohíbe el uso con IA).
- Al actualizarse el juego, los datos de capas se regeneran solos, como ya ocurre con las imágenes del mapa.

## Fuera de alcance
- Mostrar cuántos recursos hay en una casilla.
- Saber qué pez hay en cada punto de pesca genérico.
- Tiempos de reaparición, estado (cosechado o no) o cualquier dato que solo da el servidor.
- Datos de DofusDB u otras webs.

## Enfoques considerados
1. **Extraer una vez y guardar las capas aparte** — elegido. Un archivo en `cache/` con posiciones e iconos;
   `iconos.json` solo guarda qué capas están activas.
2. Convertir cada recurso en un icono normal de `iconos.json` — descartado: ~22 000 entradas, activar una capa
   añade/borra miles de iconos y el editor se vuelve lento.
3. Leer los mapas del juego en cada uso — descartado: la lectura completa tarda ~10 minutos.

## Datos del juego (verificados en la exploración)
- `Map/Data/mapdata_assets_world_*.bundle` (596): un `MonoBehaviour` por mapa con `id` y, en `references`,
  elementos `ClientInteractiveMapAnimatedElement` / `ClientInteractiveMapElement` con `gfxId`, `cellId`
  e `<interactiveId>k__BackingField`. 15 884 mapas, 45 309 interactivos, 3 470 gfx distintos.
- `Data/...mapsinformationdataroot`: `id` de mapa → `posX`, `posY`, `subAreaId`, `worldMap`.
- `Data/...subareasdataroot`: `harvestables` = ids de objeto cosechables en la subzona.
- `Data/...skillsdataroot`: `gatheredRessourceItem` (objeto) y `parentJobId` (oficio).
- `Data/...itemsdataroot`: `nameId`, `iconId`. Iconos en `Picto/Items/item_assets_1x.bundle`, ruta
  `items/1x/<iconId>.png` en su catálogo (mismo formato binario de catálogo que el mapamundi).
- `Data/...hintsdataroot` (835): `categoryId`, `gfx`, `nameId`, `x`, `y`, `worldMapId`.
  `Data/...hintcategoriesdataroot` (12): `id`, `nameId`.
- Nombres: `I18n/es.bin` — cabecera de 7 bytes, tabla de pares (id u32, posición u32) hasta la primera posición,
  textos UTF-8 con longitud LEB128.
- `Data/...jobsdataroot`: `id`, `nameId`, `iconId` (2 Leñador, 24 Minero, 26 Alquimista, 28 Campesino, 36 Pescador…).
- El juego **no** dice qué recurso es cada `gfxId`: se deduce (ver abajo).

## Deducción gfx → recurso
Para cada gfx con ≥ 5 apariciones: subzonas donde aparece (con recuento) frente a subzonas donde cada recurso
es cosechable. Precisión = apariciones dentro de subzonas del recurso / apariciones; cobertura = subzonas
compartidas / subzonas del recurso; F1.
1. Principal: pares por F1 descendente; cada gfx y cada recurso (no pesca) se asignan una vez si precisión ≥ 0,8.
   Confianza «alta» si precisión y cobertura ≥ 0,95; si no, «media».
2. Variantes (rocas de mineral, etc.): gfx sin asignar cuyo mejor candidato tiene precisión ≥ 0,95, aparece en
   ≥ 2 subzonas y gana al segundo candidato por ≥ 0,1 de F1. Confianza «variante» (se muestra como la del principal).
3. Pesca (oficio del pescador, el más frecuente entre los candidatos de los gfx 1018/1021/1839): si el mejor
   candidato es un pez con precisión y cobertura ≥ 0,95 → ese pez; si no, y aparece ≥ 20 veces → «Zona de pesca».
Resultado de la exploración: 62/62 recursos no pesqueros (44 alta, 18 media), ~22 000 posiciones; ~5 900 puntos de pesca.
El prototipo está en `scratchpad/recursos/reparto.py` y sirve de referencia, no de código final.

## Cómo se construye
- **Extracción** (nuevo `capas.py`, llamado desde `teselas.ensure_tiles` o junto a él): genera
  `cache/capas.json` y `cache/iconos_juego/<iconId>.png`. Se regenera cuando cambia `original_sha`
  (igual que las teselas) o la versión de formato. Lee los mapas desde el juego instalado (no hay copia de esos
  archivos; el parcheo no los toca). Muestra progreso; tarda minutos solo la primera vez.
- **`cache/capas.json`**:
  ```json
  {"oficios": [{"id": 2, "nombre": "Leñador", "recursos": [303, ...]}],
   "recursos": {"303": {"nombre": "Madera de fresno", "icono": "iconos_juego/38017.png", "confianza": "media",
                        "posiciones": {"1": [[x, y], ...]}}},
   "pesca": {"nombre": "Zona de pesca", "posiciones": {"1": [[x, y], ...]}},
   "categorias": [{"id": 4, "nombre": "Varios", "marcadores": {"1": [[x, y, "Arena"], ...]}}]}
  ```
  Posiciones por mapamundi (`worldMap` del mapa) y sin repetir casilla. Los mapas con `worldMap = -1` van al
  mapamundi 1 con un tercer valor `1` (= bajo tierra): `[x, y, 1]`.
- **`iconos.json`**: nuevos campos `"capas": ["recurso:303", "pesca", "categoria:4", ...]` (capas activas, en el
  orden en que se activaron) y `"capas_ocultas": ["recurso:650", ...]` (recursos ocultados por el usuario).
  La migración los añade vacíos. Una capa oculta no aparece en el panel normal ni se pinta, aunque siga en `capas`.
- **Editor**: pestaña «Capas» con los grupos plegables, casillas accesibles por teclado, «por confirmar» como
  texto junto al nombre. Las capas activas se dibujan en la cuadrícula de cada casilla (ver «Colocación»). Guardado automático como el resto.
  API: `GET /api/capas` sirve `cache/capas.json`; `/cache/iconos_juego/...` sirve los iconos.
- **Parcheo**: además de los iconos propios, dibuja cada posición de las capas activas con su icono
  (recursos: icono del juego a `tamano_por_defecto`; pesca y categorías de marcadores: forma con letra).
- **Colocación cuando coinciden capas en una casilla** (y con los iconos propios): los iconos se reparten en una
  cuadrícula centrada en la casilla, en el orden de `capas` (iconos propios primero). Tamaño en pantalla y en el
  juego: 1 icono → `tamano_por_defecto`; 2-4 → 75 % en 2×2; 5-9 → 60 % en 3×3; más de 9 → se muestran los 9
  primeros. La misma función de colocación en `comun.py` sirve al parcheo y (copiada en JS) al editor.
- **Marca «bajo tierra»**: punto oscuro con borde blanco en la esquina inferior derecha del icono.
- **Regeneración**: `cache/capas.json` guarda el contenido de los `catalog_1.0.hash` de `Map/Data`, `Data` y
  `Picto/Items` más una versión de formato; si cualquiera cambia, se regenera.
- **Marcadores del mapamundi**: forma «circulo» con la inicial de la categoría y un color por categoría,
  hasta encontrar sus iconos originales (búsqueda pendiente, no bloquea).

## Riesgos
- La deducción puede equivocarse en los recursos de confianza media (fresno, tejo, cerezo silvestre,
  olivioleta, lino, cáñamo, maíz): por eso se marcan y el usuario los comprueba en el juego.
- Muchos iconos en una zona pueden tapar el minimapa: el usuario elige qué capas activa.
- Activar muchas capas a la vez hace el parcheo más lento (más teselas a recodificar).

## Decisiones mías (revisables)
- Casilla de oficio que activa todos sus recursos.
- Iconos propios primero en la cuadrícula; luego las capas en el orden en que se activaron.
- Tamaños de la cuadrícula (100 % / 75 % / 60 %) y tope de 9 iconos por casilla.
- Marca «bajo tierra» como punto oscuro en la esquina.
- Se oculta por recurso (no por gráfico suelto).
- Regeneración según los hashes de catálogo del juego.
