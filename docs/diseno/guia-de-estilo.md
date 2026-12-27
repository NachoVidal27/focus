# FocusLoop: guía de estilo

16 de diciembre de 2026 · aprobada por Nacho

- Documento editable: https://claude.ai/artifact/9FdVEGNgnpGxhv8rdHeLoz
- Mockup con todas las pantallas: https://claude.ai/artifact/HxHiraWqBFtZkDBxwoJQTy

## Principios de diseño

FocusLoop se ve sobrio y técnico, inspirado en Raycast: vidrio oscuro, mucho contraste en el texto y un solo color de acción.

- El contenido manda. Pocos tamaños de letra bien diferenciados, nada decorativo.
- Una acción principal por pantalla. Solo esa lleva el color de acento como fondo.
- El acento es para actuar, el color de materia es para ubicarse.
- Livianas por defecto. Si una pantalla se carga, el detalle pasa a otra vista.
- Gráficos solo si ayudan a entender.
- Botones primero, atajos opcionales.
- Oscuro por defecto, claro disponible.

## Colores

| Uso | Modo oscuro | Modo claro |
| --- | --- | --- |
| Fondo detrás de la ventana | #262833 | #E6E8EF |
| Ventana (vidrio) | rgba(40,42,51,0.80) | rgba(250,250,252,0.78) |
| Tarjeta | rgba(255,255,255,0.065) | #FFFFFF + sombra suave |
| Borde de tarjeta | rgba(255,255,255,0.10) | rgba(20,22,30,0.08) |
| Texto principal | #F7F7F8 | #15161C |
| Texto de cuerpo | #E4E5EA | #2A2C35 |
| Texto secundario | #C6C7CF | #4A4C57 |
| Etiquetas y ayuda | #A3A4AE | #6B6D78 |
| Acento como texto | el acento tal cual | acento 45% mezclado con #1A1B22 |

- Acentos elegibles: azul #8FA2FF, morado #B79CFF, amarillo #FFC857 (predeterminado). Texto sobre acento: #111218.
- Materias: turquesa #3DD9C5, naranja #FFA24C, rosa #F57FBF (faltan más opciones).
- Estados: correcto #3DD9C5, error y sin audio #FF7A7A, grabando #F87171.

## Tipografía

Manrope, respaldo Segoe UI. Cifras tabulares en tiempos y conteos.

| Estilo | Tamaño | Peso | Detalle |
| --- | --- | --- | --- |
| Título de pantalla | 30 px | 700 | espaciado -0.025em |
| Título de tema | 34 px | 700 | |
| Número destacado | 52 px | 600 | |
| Título de tarjeta | 17 px | 700 | |
| Cuerpo de lectura | 16 px | 500 | interlineado 1.6 |
| Cuerpo de interfaz | 15 px | 500–600 | |
| Secundario | 13–14 px | 500 | |
| Etiqueta | 12 px | 600 | mayúsculas, espaciado 0.08em |

## Espaciado, radios y vidrio

Múltiplos de 4 px; tarjetas separadas 16 px con relleno de 20–24 px.

Radios: ventana y tarjetas 14 px · botones y campos 10 px · botonera 16 px · chips 6–7 px · píldoras redondas.

Vidrio: Mica (ventana) y Acrylic (botonera, avisos, chat) de Windows 11.

## Componentes

| Componente | Medidas y estilo |
| --- | --- |
| Botón principal | 44 px, fondo acento, texto #111218 peso 700 |
| Botón secundario | 40–44 px, borde 1 px al 16%, sin fondo |
| Ítem del menú lateral | 38 px, icono 18 px; menú de 232 px |
| Fila de tema | 72 px |
| Opción de respuesta | 56 px, letra en cuadrado de 28 px |
| Selector con radio | 60 px, borde 2 px en acento al elegir |
| Interruptor | 42 × 24 px |
| Pestañas de una materia | selector de 44 px con el número de elementos al lado del nombre |
| Fila de archivo | 60 px, formato en cuadro de 42 × 26 px; avisos en el color de acento |
| Término del glosario | 34 px, radio 9 px; los sugeridos van solo con borde |
| Botonera flotante | píldora, botones de 44 px solo icono, se atenúa sin mouse |
| Aviso | 340 px, abajo a la derecha |
| Botón "Preguntar" | 52 px redondo; chat de 380 × 470 px, o de 440 px y todo el alto al agrandarlo |

## Iconos, animación y accesibilidad

- Iconos lineales estilo Lucide, trazo 1.7 px, 16–20 px.
- Animaciones de 150–250 ms; respetar "reducir animaciones" de Windows.
- Contraste mínimo 4.5:1, zonas de clic de 44 px, iconos con nombre accesible, atajos opcionales.

## Pantallas del mockup

Panel inicial · Iniciar sesión de clase · Durante la clase · Biblioteca (clase y tema) · Transcripción · Cuestionario de estudio · Simulacro y resultado · Calendario · Configuración · Primer uso · Estados especiales · Material y glosario de la materia · Modo claro (panel, biblioteca, tema).

Sin diseñar todavía: mensajes de Telegram.
