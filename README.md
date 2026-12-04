# DofusMapMarkers

Pone tus propios marcadores en el minimapa y el mapamundi de **Dofus 3**, junto con capas de recursos
(árboles, minerales, plantas, peces) y los marcadores del mapamundi del juego. Los iconos se pintan
directamente en las imágenes del mapa del juego, así que se ven dentro del juego sin ningún programa abierto.

> **Aviso:** esta herramienta modifica archivos del juego (las imágenes del mapamundi y su catálogo).
> Modificar archivos del cliente puede ir contra las condiciones de uso de Ankama. Úsala bajo tu responsabilidad.
> Siempre guarda una copia de los originales y se puede deshacer con `restaurar.py`.

## Qué hace

- **Editor en el navegador** (`http://127.0.0.1:8765`, solo en tu ordenador) con el mapamundi del juego:
  - **Casilla**: haz clic en una casilla y pulsa «Nuevo marcador aquí». Cada marcador tiene su aspecto:
    fondo (ninguno, círculo, cuadrado, rombo, estrella o una imagen tuya), 1 o 2 caracteres
    (cualquier número, letra o símbolo de `!` a `~`), color y tamaño. «Copiar a otra casilla» lo repite en otro sitio.
  - **Capas del juego**: recursos agrupados por oficio, zonas de pesca y las categorías de marcadores del
    mapamundi (talleres, mazmorras, transporte…). Se activan con una casilla y cada capa puede tener su propio aspecto.
  - **Marcadores personalizados**: todos los que has creado, para encenderlos, apagarlos o editarlos.
- **«Aplicar al juego»** pinta los marcadores y las capas activas en el mapamundi y el minimapa.
  Si en una casilla coinciden varios, se colocan lado a lado (hasta 9).
- Todo sale de los archivos del juego instalado; no usa datos de webs externas.

### Sobre las capas de recursos
El juego no dice qué gráfico del mapa es cada recurso. La herramienta lo deduce cruzando dónde aparece cada
gráfico con los recursos que el juego declara en cada subzona. Los recursos en los que la deducción no es
segura aparecen como **«por confirmar»**: compruébalos en el juego y, si alguno está mal, ocúltalo desde el editor.
Los recursos de minas (mapas sin mapamundi propio) se pintan en el Mundo de los Doce con un punto oscuro en la esquina.

## Requisitos

- Windows con **Dofus 3** instalado.
- **Python 3.12** o posterior.
- Paquetes: `pip install UnityPy Pillow etcpak` (para las pruebas, además `pytest`).

## Puesta en marcha

1. Clona el repositorio.
2. La primera vez que abras el editor se crea `iconos.json` a partir de `iconos.ejemplo.json`, con la carpeta
   habitual de Dofus 3 (`%LOCALAPPDATA%/Ankama/Dofus-dofus3`). Si tu juego está en otro sitio, cambia
   `carpeta_juego` en `iconos.json` por la carpeta que contiene `Dofus_Data`.
3. Abre el editor con `editor.bat` (o `python editor.py`). La primera vez extrae las imágenes del mapa y prepara
   las capas: tarda unos minutos y después es inmediato. Al actualizarse el juego se regeneran solas.
4. Pon tus marcadores y activa las capas que quieras. Se guardan solos en `iconos.json`.
5. **Cierra Dofus** y pulsa «Aplicar al juego». Abre Dofus para verlos.

## Otros comandos

| Comando | Qué hace |
|---|---|
| `python parchear.py --vista-previa` | Genera las imágenes con los iconos en `vista_previa/` sin tocar el juego |
| `python parchear.py` | Aplica los iconos al juego (igual que el botón del editor; Dofus cerrado) |
| `python restaurar.py` | Devuelve al juego los archivos originales del mapa |
| `python capas.py` | Regenera los datos de las capas de recursos |
| `python -m pytest` | Ejecuta las pruebas |

Si el launcher de Ankama actualiza o repara el juego, los iconos desaparecen: vuelve a pulsar «Aplicar al juego».

## Archivos

| Archivo | Para qué |
|---|---|
| `editor.py`, `editor/index.html` | Servidor local y página del editor |
| `parchear.py` | Dibuja los iconos en las teselas del mapamundi y escribe el juego |
| `restaurar.py` | Deshace el parcheo |
| `teselas.py` | Extrae las imágenes del mapa para el editor |
| `capas.py`, `juego.py`, `deduccion.py` | Leen los datos del juego y deducen las posiciones de los recursos |
| `comun.py` | Configuración, geometría del mapa y dibujo de iconos (compartido) |
| `iconos.json` | Tus marcadores, capas activas y aspectos (personal: no se sube al repositorio) |
| `iconos.ejemplo.json` | Punto de partida de `iconos.json` |
| `docs/` | Diseños y planes de cada parte |

Se generan en local y no se suben: `iconos.json`, `copia_original/` (copia de los archivos originales del juego),
`cache/` (imágenes y capas), `vista_previa/` y `estado.json`.
