# 0006 · Panel de inicio y calendario

Decidido por Nacho el 2026-12-22 ("todo A"). Historias H23 a H27.

## 1. Cómo se cargan las clases de la semana

| Opción | A favor | En contra |
|---|---|---|
| **Horario semanal por materia** (elegida) | Se carga una vez por semestre y el calendario se llena solo. | Una clase que se mueve de día se carga aparte, como evento. |
| Cada clase como evento suelto | Más simple de construir. | Unas 60 clases para cargar por semestre. |

El semestre es uno solo (Ajustes → Materias y horarios); cambiarlo mueve el de todos los horarios.

## 2. Las materias tienen tabla propia

Antes una materia existía recién al grabar su primera clase, y su color salía del orden de aparición. Ahora la tabla `materias` guarda nombre y color, y se edita en Ajustes. La migración 0004 copia las materias que ya existían con el mismo color que tenían. Máximo 4; los colores son los tres de la guía y la cuarta repite. Las clases siguen guardando el nombre de la materia: cambiarle el nombre lo cambia también en sus clases.

## 3. Recordatorios con Focus cerrado

| Opción | A favor | En contra |
|---|---|---|
| **Bandeja de Windows + arrancar con Windows** (elegida) | No cuesta nada y avisa con notificaciones de Windows aunque no abras Focus. | Con la PC apagada no hay aviso: eso lo cubre Telegram más adelante. |
| Avisar solo al abrir Focus | Lo más simple. | Si no lo abrís, la entrega se pasa. |
| Tarea programada de Windows | Avisa sin Focus corriendo. | Más frágil y más difícil de explicar a un tester. |

- La X de la ventana la esconde; Focus sigue en la bandeja. Para salir del todo: clic derecho en el ícono → "Salir de Focus".
- Arrancar con Windows viene prendido en el instalador y se apaga en Ajustes. En modo desarrollo viene apagado, porque abriría una ventana sin la página.
- Si se abre Focus otra vez estando en la bandeja, se muestra el que ya corre: dos copias tendrían dos motores escribiendo la misma base.
- Avisos: entregas y parciales 3 y 1 días antes (configurable), desde las 9 de la mañana; si Focus estuvo cerrado el día justo, avisa apenas puede, nunca después de la fecha. Clases: 10 minutos antes, con un botón "Iniciar sesión" dentro de Focus. Cada aviso sale una sola vez (tabla `avisos`).

## 4. Fechas dichas en clase

Las detecta Haiku en el mismo pedido que ya divide la clase en temas, así que casi no suma costo. Se le pasa la fecha de la clase para que entienda "el viernes que viene". Se descartan las fechas pasadas o mal escritas. Aparecen como "Detectado en clase" en el panel y el calendario, con Agregar (abre el formulario ya completo) y Descartar.

| Opción | A favor | En contra |
|---|---|---|
| **Al terminar la clase, junto con los temas** (elegida) | Centavos al mes y sin interrumpir. | Aparecen cuando la clase ya se procesó. |
| También en vivo | Te enterás en el momento. | Interrumpe y duplica el trabajo. |

## 5. Qué entra y qué no

Entra: panel de inicio, calendario por mes y por semana, carga manual (clase, entrega, parcial u otro), horario por materia, recordatorios, aviso antes de clase y fechas detectadas.

Queda para después: Google Calendar, Telegram, "Tomar cuestionario" en el panel (llega con las preguntas) y el sonido de los avisos.

No estaban en el mockup y siguen el estilo de las otras pantallas: la tarjeta "Materias y horarios", la de "Recordatorios" en Ajustes y el formulario para cargar un evento.
