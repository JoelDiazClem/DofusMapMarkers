# Resultado de la auditoría 002

Arreglados los 7 puntos.

| # | Arreglo | Comprobación |
|---|---------|--------------|
| 1 | Los marcos de casilla llevan un halo negro de 4 px debajo del color | Negro sobre los píxeles del mapa ≥ 2,2:1 en el peor punto y ≥ 3:1 en el 99 %; ámbar sobre negro 9,7:1 y blanco sobre negro 21:1. Captura r2_1. |
| 2 | El foco del mapa se dibuja dentro del canvas (negro 6 px + ámbar 3 px) en vez de un `outline` sobre la imagen | Playwright: el borde del canvas es negro o ámbar con el foco puesto |
| 3 | «Cargando el mapa…» va sobre una pastilla del color del panel | 12,8:1 |
| 4 | En móvil, selector de color y barra de tamaño de 44 px | Playwright a 390 px: ambos ≥ 44 px |
| 5 | Ayuda visible con las teclas del mapa cuando se enfoca con teclado; se oculta al salir | Playwright |
| 6 | `label[for]` con `cursor: pointer` | — |
| 7 | `#fPrev` con `width`/`height` que siguen al tamaño | Playwright: width 40 tras mover la barra a 40 |
