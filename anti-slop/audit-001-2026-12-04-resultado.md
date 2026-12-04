# Resultado de la auditoría 001

Arreglados los 15 puntos (commit d4b4d9e).

| # | Arreglo | Comprobación |
|---|---------|--------------|
| 1 | Mapa con `tabindex`, flechas para mover la casilla, `+`/`-` para zoom, Intro para ir al panel | Playwright: flechas mueven [x,y], `+` aumenta la escala, Intro enfoca el panel |
| 2 | «Añadir» y la lista de tipos son `<button>` | Playwright: todas las filas `[data-poner]` son BUTTON; añadir con Intro guarda en iconos.json |
| 3 | Rojo #ff7b72 | 5,39:1 sobre botón, 6,31:1 sobre panel |
| 4 | Bordes #7a8291 | 3,52:1 sobre campo, 4,12:1 sobre panel |
| 5 | `:focus-visible` ámbar de 2 px | 7,38:1 sobre panel; visible en el canvas y en los botones (captura a11y_2) |
| 6 | `label for`, `alt` en imágenes, `aria-label` en el canvas, `role=tab` con `aria-selected`, `<main>` | Playwright: 6/6 campos con label, todas las imágenes con alt, flechas entre pestañas |
| 7 | `:active`, `cursor: not-allowed` en desactivados; tipo en edición con borde ámbar y negrita además del fondo | Playwright: un único `aria-current=true` |
| 8 | «Cargando el mapa…» hasta que se ven las teselas; aviso si faltan imágenes | Playwright: el aviso desaparece tras cargar |
| 9 | Por debajo de 760 px el panel pasa debajo del mapa; controles de 44 px | Playwright a 390 px: sin scroll horizontal, controles ≥ 44 px |
| 10 | `anti-slop/DESIGN.md` con lectura de diseño, diales y razones | — |
| 11 | Razón del tema oscuro escrita en DESIGN.md | — |
| 12 | Tildes y eñes en todos los mensajes | revisado en comun.py, parchear.py, editor.py, restaurar.py, teselas.py |
| 13 | Separadores decorativos eliminados en Python y JS | `grep` sin resultados |
| 14 | Escape cierra el registro y devuelve el foco a «Aplicar» | Playwright |
| 15 | Subtítulos en tipo de oración, sin mayúsculas ni espaciado | — |
