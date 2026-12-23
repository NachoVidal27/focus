"""Todo lo que tiene que ver con hablarle a Claude: la clave, los precios y los pedidos.

- Paso 1, Haiku: lee la clase entera (líneas numeradas), dice en qué línea empieza cada tema y anota
  las fechas que se dijeron (entregas, parciales...) para sugerirlas en el calendario.
- Paso 2, Sonnet: lee solo las líneas de un tema y escribe sus puntos clave.
- Preguntas, Haiku: las escribe leyendo un tramo de la clase, y revisa las que salieron en vivo.
- Chat, Haiku: responde con los fragmentos que encontró la búsqueda y cita de dónde sacó cada cosa. Al
  cerrar la conversación, anota lo que se aprendió.

Todos devuelven JSON con una forma fija ("salida estructurada"), menos la respuesta del chat, que es
texto con citas. La API garantiza que respeta el esquema, así no hay que interpretar texto libre. En
lugar de minutos les pedimos números de línea, que son fáciles de verificar; el minuto exacto lo
ponemos nosotros.
"""
import json
import random
from datetime import date, datetime

import anthropic
import keyring

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
MAX_SALIDA = 16000  # incluye lo que el modelo "piensa" antes de contestar

# USD por millón de tokens (entrada, salida). Revisado el 2026-12-21 en
# https://platform.claude.com/docs/en/about-claude/pricing
PRECIOS = {HAIKU: (0.10, 0.50), SONNET: (2.00, 10.00)}
HAIKU_LARGO = (0.50, 2.50)  # Haiku cobra más si el pedido supera los 100.000 tokens

_SERVICIO, _USUARIO = "Focus", "clave-claude"  # cómo figura en el Administrador de credenciales


# ---------- clave ----------

def leer_clave():
    return keyring.get_password(_SERVICIO, _USUARIO)


def guardar_clave(clave):
    keyring.set_password(_SERVICIO, _USUARIO, clave)


def crear_cliente(clave=None):
    """Cliente con la clave guardada, o None si todavía no se cargó ninguna."""
    clave = clave or leer_clave()
    return anthropic.Anthropic(api_key=clave) if clave else None


def explicar(e):
    """Traduce un error de la API a algo que el usuario pueda resolver."""
    if isinstance(e, anthropic.AuthenticationError):
        return "Claude no reconoce la clave. Revisala en Configuración."
    if isinstance(e, anthropic.PermissionDeniedError):
        return "La clave no tiene permiso para usar este modelo de Claude."
    if isinstance(e, anthropic.RateLimitError):
        return "Claude está limitando los pedidos de tu cuenta. Probá de nuevo en unos minutos."
    if isinstance(e, anthropic.APIStatusError):
        if "credit balance" in str(e.message).lower():
            return "La cuenta de Claude no tiene saldo. Se carga en platform.claude.com, en Billing."
        return f"Claude devolvió un error ({e.status_code}): {e.message}"
    if isinstance(e, anthropic.APIConnectionError):
        return "No pude conectarme con Claude. Revisá la conexión a internet."
    return str(e)


# ---------- costos ----------

def costo(modelo, entrada, salida, lote=False):
    p_entrada, p_salida = HAIKU_LARGO if modelo == HAIKU and entrada > 100_000 else PRECIOS[modelo]
    return (entrada * p_entrada + salida * p_salida) / 1e6 * (0.5 if lote else 1)


def estimar(pedido, lote=False):
    """Costo aproximado ANTES de enviar, tirando a alto: ~3 letras por token y 4.000 de respuesta."""
    letras = len(pedido["system"]) + sum(
        len(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"], ensure_ascii=False))
        for m in pedido["messages"])
    return costo(pedido["model"], letras // 3, 4000, lote)


# ---------- pedidos ----------

def _objeto(**propiedades):
    return {"type": "object", "properties": propiedades, "required": list(propiedades),
            "additionalProperties": False}


_TEXTO, _ENTERO = {"type": "string"}, {"type": "integer"}
TIPOS_FECHA = ["clase", "entrega", "parcial", "otro"]
ESQUEMA_TEMAS = _objeto(
    temas={"type": "array", "items": _objeto(titulo=_TEXTO, linea_inicio=_ENTERO, es_contenido={"type": "boolean"})},
    fechas={"type": "array", "items": _objeto(
        tipo={"type": "string", "enum": TIPOS_FECHA}, titulo=_TEXTO, fecha=_TEXTO, hora=_TEXTO, linea=_ENTERO)})
ESQUEMA_RESUMEN = _objeto(idea_central=_TEXTO, puntos={"type": "array", "items": _objeto(
    texto=_TEXTO, ejemplo=_TEXTO, linea=_ENTERO)})

SISTEMA_TEMAS = """Dividís la transcripción de una clase universitaria en temas, para que un estudiante la repase.

Cada línea empieza con su número entre corchetes. La transcripción es automática: puede tener palabras mal reconocidas.

Devolvé los temas en orden. Para cada uno:
- titulo: corto y concreto, como lo buscaría el estudiante ("Camino crítico", no "Explicación del docente").
- linea_inicio: número de la línea donde empieza. Cada tema llega hasta donde empieza el siguiente, así que el primero empieza en la primera línea.
- es_contenido: false si es charla, recreo, problemas técnicos o avisos administrativos; true si es materia de estudio.

Un tema es algo que se estudia por separado: una clase de dos horas suele tener entre 4 y 12. No abras un tema nuevo por un ejemplo o una pregunta sobre el mismo asunto.

Además, en fechas, anotá cada fecha futura que el docente da para algo que el estudiante tiene que tener en cuenta: una entrega, un parcial, una clase que se cambia de día, una consulta. Para cada una:
- tipo: entrega, parcial, clase u otro.
- titulo: corto, como iría en un calendario ("Entrega TP3", "Segundo parcial").
- fecha: AAAA-MM-DD. Calculala a partir de la fecha de la clase ("el viernes que viene", "el 26").
- hora: HH:MM si se dijo, o una cadena vacía.
- linea: número de la línea donde se dice.
No anotes fechas pasadas, ejemplos de un ejercicio ni fechas dudosas. Si no hay ninguna, devolvé la lista vacía."""

SISTEMA_RESUMEN = """Escribís el resumen de un tema de una clase universitaria, para que un estudiante lo repase antes del parcial.

Recibís el tramo de la transcripción donde se trató el tema. Cada línea empieza con su número entre corchetes. La transcripción es automática: corregí los términos mal reconocidos cuando el contexto lo deje claro.

- idea_central: una o dos frases con lo esencial del tema.
- puntos: los puntos clave, en el orden de la clase. En cada uno:
  - texto: la idea completa, entendible sin haber visto la clase. Incluí definiciones, fórmulas y pasos cuando se dieron.
  - ejemplo: el ejemplo que se dio en clase para ese punto, o una cadena vacía si no hubo.
  - linea: número de la línea donde se explica.

Usá solo lo que se dijo en la clase: no agregues conocimientos ni ejemplos propios. Si algo se entiende a medias, decilo en lugar de completarlo. Escribí en español rioplatense, claro y directo."""


_PREGUNTA = dict(enunciado=_TEXTO, correcta=_TEXTO, distractores={"type": "array", "items": _TEXTO}, explicacion=_TEXTO,
                 linea=_ENTERO)
ESQUEMA_PREGUNTAS = _objeto(preguntas={"type": "array", "items": _objeto(**_PREGUNTA)})
ESQUEMA_REVISION = _objeto(revisiones={"type": "array", "items": _objeto(
    numero=_ENTERO, veredicto={"type": "string", "enum": ["bien", "corregir", "descartar"]}, **_PREGUNTA)})

_REGLAS_PREGUNTA = """- enunciado: una pregunta que haga pensar: aplicar la idea a un caso, comparar, encontrar la causa o el error. No preguntes por una frase textual, un número suelto ni algo anecdótico de la clase. Tiene que entenderse sola, sin decir "según el docente" ni "en la clase". Hasta 280 caracteres.
- correcta: la respuesta correcta, una sola y sin discusión según lo que se explicó.
- distractores: exactamente 3 respuestas incorrectas pero creíbles, como los errores que comete alguien que entendió a medias. Del mismo largo y estilo que la correcta. Nunca absurdas, ni "todas las anteriores" o "ninguna". La correcta y los distractores, de hasta 90 caracteres cada uno: también salen en Telegram, que no acepta opciones más largas.
- explicacion: una a tres frases que digan por qué es esa y dónde está la confusión más común. La primera frase, de menos de 200 caracteres, tiene que alcanzar sola para entender por qué es la correcta. Las opciones se mezclan, así que no las nombres por letra ni por posición.
- linea: número de la línea donde se explica la respuesta.

Usá solo lo que se explicó en la clase. La transcripción es automática y puede tener palabras mal reconocidas: si un tramo no se entiende, no preguntes sobre eso. Escribí en español rioplatense, claro y directo."""

SISTEMA_PREGUNTAS = f"""Escribís preguntas de opción múltiple para que un estudiante universitario compruebe si entendió un tramo de su clase.

Cada línea de la transcripción empieza con su número entre corchetes. En cada pregunta:
{_REGLAS_PREGUNTA}

Cada pregunta trata una idea distinta y ninguna repite las que ya se hicieron. La cantidad pedida es un máximo: si el tramo da para menos preguntas buenas, devolvé menos. Si es charla, recreo, avisos o casi no hay contenido de estudio, devolvé la lista vacía. Nunca rellenes."""

SISTEMA_REVISION = f"""Revisás preguntas de opción múltiple que se escribieron durante una clase universitaria a partir de una transcripción rápida, con errores. Ahora tenés la transcripción definitiva.

Cada línea de la transcripción empieza con su número entre corchetes. Devolvé una revisión por cada pregunta, con su numero y un veredicto:
- bien: la pregunta, la respuesta correcta y la explicación coinciden con lo que se dijo. Dejá los demás campos vacíos y linea en 0.
- corregir: la idea sirve, pero algo salió de una palabra mal escuchada. Devolvé la pregunta completa ya corregida.
- descartar: no tiene respaldo en la clase, es ambigua o no vale la pena. Dejá los demás campos vacíos y linea en 0.

Cuando corrijas una pregunta:
{_REGLAS_PREGUNTA}"""


SISTEMA_CHAT = """Sos el chat de estudio de una materia universitaria. Respondés las dudas de un estudiante usando solo lo que se dijo en sus clases.

Con cada pregunta recibís el índice de las clases y los fragmentos de la transcripción que encontró un buscador. Los fragmentos son automáticos: pueden tener palabras mal reconocidas, y alguno puede no tener que ver con la pregunta. Corregí los términos cuando el contexto lo deje claro e ignorá lo que no sirva.

- Usá solo esos fragmentos y el índice. No agregues conocimientos, ejemplos ni fórmulas propias, aunque sepas la respuesta.
- Si la respuesta no está, decilo en una frase ("No encontré eso en tus clases") y, si hay algo cercano que sí se dio, nombralo. No la completes por tu cuenta.
- Si está solo en parte, respondé esa parte y decí qué falta.
- El índice sirve para saber qué se dio y cuándo; para explicar un tema, usá los fragmentos.
- Si dos clases dicen cosas distintas, contá las dos y de qué clase es cada una.
- El estudiante no ve los fragmentos ni sabe que existen: no los nombres, ni al índice ni al buscador. Tampoco supongas qué se dijo antes o después de ellos; si falta algo, decí que no lo encontraste en sus clases.

Empezá por la respuesta, sin saludar ni repetir la pregunta. Sé breve: hasta unas 120 palabras, salvo que pidan más detalle. Escribí en español rioplatense, claro y directo. Podés usar **negrita** para los conceptos clave y listas con guiones; nada de títulos, tablas ni LaTeX. No escribas los minutos ni los números de clase como referencia: la app los muestra aparte."""

SISTEMA_APRENDIDO = """Un estudiante conversó con el chat de estudio de su materia. La conversación se va a borrar: anotá lo que aprendió, para que lo repase antes del parcial.

- titulo: de qué se trató, en pocas palabras ("Camino crítico y holguras").
- puntos: las ideas que le quedaron aclaradas, de 1 a 5. En cada una:
  - texto: la idea completa en una o dos frases, entendible sin haber leído la conversación.
  - fuente: el número entre corchetes de la fuente que la respalda, o -1 si ninguna.

Usá solo lo que respondió el chat, sin agregar nada. No cuentes la conversación ("preguntó por..."): escribí las ideas. Lo que el chat dijo que no encontró no se anota. Si no quedó ninguna idea de estudio, devolvé puntos vacío. Escribí en español rioplatense, claro y directo."""
ESQUEMA_APRENDIDO = _objeto(titulo=_TEXTO, puntos={"type": "array", "items": _objeto(texto=_TEXTO, fuente=_ENTERO)})


def numerar(segmentos):
    """[(segundo, texto)] -> '[0] texto', una por línea"""
    return "\n".join(f"[{i}] {texto}" for i, (_, texto) in enumerate(segmentos))


def _pedido(modelo, sistema, contenido, esquema):
    return {"model": modelo, "max_tokens": MAX_SALIDA, "system": sistema,
            "messages": [{"role": "user", "content": contenido}],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": esquema}}}


_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def pedido_temas(materia, segmentos, dia_clase):
    """dia_clase: date. Hace falta para entender "el viernes que viene"."""
    return _pedido(HAIKU, SISTEMA_TEMAS,
                   f"Materia: {materia or 'sin especificar'}\n"
                   f"Fecha de la clase: {_DIAS[dia_clase.weekday()]} {dia_clase.isoformat()}\n\n"
                   f"<transcripcion>\n{numerar(segmentos)}\n</transcripcion>", ESQUEMA_TEMAS)


def pedido_resumen(materia, titulo, titulos, tramo):
    return _pedido(SONNET, SISTEMA_RESUMEN,
                   f"Materia: {materia or 'sin especificar'}\nTemas de la clase: {'; '.join(titulos)}\n"
                   f"Tema a resumir: {titulo}\n\n"
                   f"<transcripcion>\n{numerar(tramo)}\n</transcripcion>", ESQUEMA_RESUMEN)


def _lista(titulo, renglones):
    return f"{titulo}\n" + "\n".join(f"- {r}" for r in renglones) + "\n\n" if renglones else ""


def pedido_preguntas(materia, tema, tramo, cantidad, hechas=(), gustaron=(), no_gustaron=()):
    """tema: el título, o None en las preguntas en vivo, que todavía no tienen tema."""
    return _pedido(HAIKU, SISTEMA_PREGUNTAS,
                   f"Materia: {materia or 'sin especificar'}\n" + (f"Tema: {tema}\n" if tema else "")
                   + f"Cantidad: hasta {cantidad}\n\n"
                   + _lista("Preguntas que ya se hicieron (no las repitas):", hechas)
                   + _lista("Preguntas de esta materia que al estudiante le sirvieron:", gustaron)
                   + _lista("Preguntas de esta materia que no le sirvieron (evitá ese estilo):", no_gustaron)
                   + f"<transcripcion>\n{numerar(tramo)}\n</transcripcion>", ESQUEMA_PREGUNTAS)


def pedido_revision(materia, segmentos, preguntas):
    """preguntas: filas de la base. Se numeran desde 0, en el mismo orden."""
    texto = "\n\n".join(
        f"Pregunta {i}: {p['enunciado']}\nCorrecta: {(o := json.loads(p['opciones']))[p['correcta']]}\n"
        f"Incorrectas: {' | '.join(x for j, x in enumerate(o) if j != p['correcta'])}\nExplicación: {p['explicacion']}"
        for i, p in enumerate(preguntas))
    return _pedido(HAIKU, SISTEMA_REVISION,
                   f"Materia: {materia or 'sin especificar'}\n\n<preguntas>\n{texto}\n</preguntas>\n\n"
                   f"<transcripcion>\n{numerar(segmentos)}\n</transcripcion>", ESQUEMA_REVISION)


def _fuente(titulo, bloques):
    """Un resultado de búsqueda citable. Claude cita bloques enteros: cada frase va en el suyo."""
    return {"type": "search_result", "source": titulo, "title": titulo, "citations": {"enabled": True},
            "content": [{"type": "text", "text": b} for b in bloques]}


def pedido_chat(materia, fuentes, historia, pregunta):
    """fuentes: [(titulo, [texto])]. historia: [(rol, texto)], sin los fragmentos que usó cada respuesta."""
    contenido = [_fuente(titulo, bloques) for titulo, bloques in fuentes]
    contenido.append({"type": "text", "text": f"Materia: {materia or 'sin especificar'}\n\n{pregunta}"})
    return {"model": HAIKU, "max_tokens": MAX_SALIDA, "system": SISTEMA_CHAT,
            "messages": [*({"role": rol, "content": texto} for rol, texto in historia),
                         {"role": "user", "content": contenido}],
            "output_config": {"effort": "low"}}  # que conteste rápido: la búsqueda ya hizo la parte difícil


def pedido_aprendido(materia, mensajes, fuentes):
    """mensajes: [(rol, texto)]. fuentes: los rótulos de lo que se citó, en orden."""
    charla = "\n\n".join(f"{'Estudiante' if rol == 'user' else 'Chat'}: {texto}" for rol, texto in mensajes)
    return _pedido(HAIKU, SISTEMA_APRENDIDO,
                   f"Materia: {materia or 'sin especificar'}\n\n<fuentes>\n"
                   + "\n".join(f"[{i}] {f}" for i, f in enumerate(fuentes))
                   + f"\n</fuentes>\n\n<conversacion>\n{charla}\n</conversacion>", ESQUEMA_APRENDIDO)


# ---------- respuestas ----------

class RespuestaInvalida(Exception):
    pass


class SinClave(Exception):
    def __str__(self):
        return "Falta la clave de Claude. Cargala en Configuración."


def leer_json(mensaje):
    if mensaje.stop_reason == "refusal":
        raise RespuestaInvalida("Claude no quiso procesar este texto.")
    if mensaje.stop_reason == "max_tokens":
        raise RespuestaInvalida("La respuesta de Claude quedó cortada por ser demasiado larga.")
    return json.loads(next(b.text for b in mensaje.content if b.type == "text"))


def leer_chat(mensaje):
    """-> (texto, [(fuente, bloque)]): lo que citó, en orden y sin repetir."""
    if mensaje.stop_reason == "refusal":
        raise RespuestaInvalida("Claude no quiso responder esta pregunta.")
    bloques = [b for b in mensaje.content if b.type == "text"]
    texto = "".join(b.text for b in bloques).strip()
    if not texto:
        raise RespuestaInvalida("Claude no llegó a escribir la respuesta. Probá de nuevo.")
    return texto, list(dict.fromkeys(
        (c.search_result_index, c.start_block_index)
        for b in bloques for c in b.citations or [] if c.type == "search_result_location"))


def leer_temas(mensaje, segmentos):
    """-> [{inicio_s, fin_s, titulo, es_contenido}], sin huecos: cada tema termina donde empieza el otro."""
    por_inicio = {}
    for t in sorted(leer_json(mensaje)["temas"], key=lambda t: t["linea_inicio"]):
        if 0 <= t["linea_inicio"] < len(segmentos):
            # el primer tema cubre desde el principio de la clase, aunque Claude diga otra línea
            inicio = segmentos[t["linea_inicio"] if por_inicio else 0][0]
            por_inicio.setdefault(inicio, t)
    if not por_inicio:
        raise RespuestaInvalida("Claude no encontró temas en la transcripción.")
    fines = [*list(por_inicio)[1:], None]
    return [{"inicio_s": inicio, "fin_s": fin, "titulo": t["titulo"], "es_contenido": t["es_contenido"]}
            for (inicio, t), fin in zip(por_inicio.items(), fines)]


def leer_fechas(mensaje, segmentos, dia_clase):
    """-> [{tipo, titulo, fecha, hora, inicio_s, cita}]: solo fechas válidas, de la clase en adelante."""
    fechas = []
    for f in leer_json(mensaje).get("fechas", []):
        try:
            dia = date.fromisoformat(f["fecha"])
            hora = datetime.strptime(f["hora"], "%H:%M").strftime("%H:%M") if f["hora"] else None
        except ValueError:
            continue
        if dia < dia_clase or not 0 <= f["linea"] < len(segmentos) or f["tipo"] not in TIPOS_FECHA:
            continue
        segundo, cita = segmentos[f["linea"]]
        fechas.append({"tipo": f["tipo"], "titulo": f["titulo"].strip()[:80], "fecha": dia.isoformat(),
                       "hora": hora, "inicio_s": segundo, "cita": cita})
    return fechas


def leer_resumen(mensaje, tramo):
    datos = leer_json(mensaje)
    ultima = len(tramo) - 1
    return {"idea_central": datos["idea_central"],
            "puntos": [{"texto": p["texto"], "ejemplo": p["ejemplo"],
                        "inicio_s": tramo[min(max(p["linea"], 0), ultima)][0]} for p in datos["puntos"]]}


def _leer_pregunta(p, tramo):
    """-> la pregunta lista para guardar, o None si vino incompleta. Las opciones las mezclamos nosotros:
    los modelos tienden a poner la correcta siempre en el mismo lugar."""
    enunciado, correcta, explicacion = (p[c].strip() for c in ("enunciado", "correcta", "explicacion"))
    opciones = [correcta, *(d.strip() for d in p["distractores"])]
    if not enunciado or not explicacion or not all(opciones) or len(opciones) != 4:
        return None
    if len({o.lower() for o in opciones}) != 4 or not 0 <= p["linea"] < len(tramo):
        return None
    random.shuffle(opciones)
    return {"enunciado": enunciado, "opciones": opciones, "correcta": opciones.index(correcta),
            "explicacion": explicacion, "inicio_s": tramo[p["linea"]][0]}


def leer_preguntas(mensaje, tramo, cantidad):
    leidas = [_leer_pregunta(p, tramo) for p in leer_json(mensaje)["preguntas"]]
    return [p for p in leidas if p][:cantidad]


def leer_revision(mensaje, segmentos, preguntas):
    """-> (ids que quedan, ids que se descartan, {id: pregunta corregida}). Ante la duda, se descarta."""
    revisiones = {r["numero"]: r for r in leer_json(mensaje)["revisiones"]}
    bien, descartadas, corregidas = [], [], {}
    for i, p in enumerate(preguntas):
        r = revisiones.get(i)
        if r and r["veredicto"] == "bien":
            bien.append(p["id"])
        elif r and r["veredicto"] == "corregir" and (nueva := _leer_pregunta(r, segmentos)):
            corregidas[p["id"]] = nueva
        else:
            descartadas.append(p["id"])
    return bien, descartadas, corregidas
