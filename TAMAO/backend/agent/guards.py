import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

DIAS_SEMANA = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "domingo": 6,
}

MESES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

ZONA_HORARIA = ZoneInfo("America/Mexico_City")

NOMBRES_DIAS = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)

NOMBRES_MESES = (
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


@dataclass
class GuardState:
    """Estado de las respuestas deterministas de la agenda."""

    pending_move: dict[str, Any] | None = None


def normalizar_texto(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(
        caracter for caracter in texto if unicodedata.category(caracter) != "Mn"
    )


def resolver_rango_semana(mensaje: str, hoy: date) -> tuple[date, date] | None:
    """Resuelve una semana calendario relativa a la semana actual."""
    texto = normalizar_texto(mensaje)
    actual = hoy - timedelta(days=hoy.weekday())
    desplazamiento: int | None = None

    ancla = re.search(
        r"\bsemana\s+(?:del?|de)\s+((?:20\d{2}-\d{1,2}-\d{1,2})|"
        r"(?:[0-3]?\d\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|"
        r"julio|agosto|septiembre|octubre|noviembre|diciembre)"
        r"(?:\s+de\s+20\d{2})?))\b",
        texto,
    )
    if ancla:
        fecha_ancla = resolver_fecha_usuario(ancla.group(1), hoy)
        if fecha_ancla:
            inicio = fecha_ancla - timedelta(days=fecha_ancla.weekday())
            return inicio, inicio + timedelta(days=6)

    if re.search(
        r"\b(?:semana\s+(?:pasada|anterior|previa)|(?:pasada|anterior)\s+semana)\b",
        texto,
    ):
        desplazamiento = -1
    elif re.search(r"\b(?:la\s+)?(?:pasada|anterior)\b", texto):
        desplazamiento = -1
    elif re.search(
        r"\b(?:proxima\s+semana|siguiente\s+semana|semana\s+(?:siguiente|que\s+viene))\b",
        texto,
    ):
        desplazamiento = 1
    elif re.search(r"\b(?:la\s+)?(?:siguiente|proxima)\b", texto):
        desplazamiento = 1
    elif re.search(
        r"\b(?:semana\s+subsiguiente|dentro\s+de\s+dos\s+semanas)\b",
        texto,
    ):
        desplazamiento = 2
    else:
        numeros = {
            "una": 1,
            "un": 1,
            "dos": 2,
            "tres": 3,
            "cuatro": 4,
            "cinco": 5,
            "seis": 6,
            "siete": 7,
            "ocho": 8,
            "nueve": 9,
            "diez": 10,
        }
        distancia = re.search(
            r"\b(?:en|dentro\s+de)\s+(\d+|una?|dos|tres|cuatro|cinco|"
            r"seis|siete|ocho|nueve|diez)\s+semanas?\b",
            texto,
        )
        if distancia:
            valor = distancia.group(1)
            desplazamiento = int(valor) if valor.isdigit() else numeros[valor]
        elif re.search(
            r"\b(?:esta\s+semana|semana\s+actual|la\s+semana|semana)\b",
            texto,
        ):
            desplazamiento = 0

    if desplazamiento is None:
        return None
    inicio = actual + timedelta(weeks=desplazamiento)
    return inicio, inicio + timedelta(days=6)


def resolver_fecha_usuario(mensaje: str, hoy: date) -> date | None:
    texto = normalizar_texto(mensaje)
    fechas: set[date] = set()

    for coincidencia in re.finditer(
        r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b",
        texto,
    ):
        try:
            fechas.add(date(*(int(parte) for parte in coincidencia.groups())))
        except ValueError:
            continue

    for coincidencia in re.finditer(
        r"\b([0-3]?\d)[/-]([01]?\d)(?:[/-](20\d{2}))?\b",
        texto,
    ):
        dia, mes, anio = coincidencia.groups()
        try:
            fecha = date(int(anio or hoy.year), int(mes), int(dia))
        except ValueError:
            continue
        if anio is None and fecha < hoy:
            try:
                fecha = fecha.replace(year=fecha.year + 1)
            except ValueError:
                continue
        fechas.add(fecha)

    for coincidencia in re.finditer(
        r"\b([0-3]?\d)\s+de\s+"
        r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
        r"septiembre|octubre|noviembre|diciembre)"
        r"(?:\s+de\s+(20\d{2}))?\b",
        texto,
    ):
        dia, mes, anio = coincidencia.groups()
        try:
            fecha = date(
                int(anio or hoy.year),
                MESES[mes],
                int(dia),
            )
        except ValueError:
            continue
        if anio is None and fecha < hoy:
            try:
                fecha = fecha.replace(year=fecha.year + 1)
            except ValueError:
                continue
        fechas.add(fecha)

    relativos = (
        (r"\bpasado\s+manana\b", hoy + timedelta(days=2)),
        (r"(?<!pasado )\bmanana\b", hoy + timedelta(days=1)),
        (r"\banteayer\b", hoy - timedelta(days=2)),
        (r"\bayer\b", hoy - timedelta(days=1)),
        (r"\bhoy\b", hoy),
    )
    for patron, fecha in relativos:
        coincidencia = re.search(patron, texto)
        if coincidencia:
            if patron == r"\bpasado\s+manana\b" and texto[
                : coincidencia.start()
            ].endswith("la "):
                continue
            if patron == r"(?<!pasado )\bmanana\b" and texto[
                : coincidencia.start()
            ].endswith("la "):
                continue
            fechas.add(fecha)

    for coincidencia in re.finditer(
        r"\b(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b",
        texto,
    ):
        prefijo = texto[max(0, coincidencia.start() - 30) : coincidencia.start()]
        sufijo = texto[coincidencia.end() : coincidencia.end() + 20]
        if not re.search(
            r"\b(?:para(?:\s+el)?|al|a|el|este|esta|proximo|siguiente|"
            r"ultimo|ultima|pasado|pasada|hasta(?:\s+el)?|antes\s+del)\s*$",
            prefijo,
        ):
            continue

        diferencia = (DIAS_SEMANA[coincidencia.group(1)] - hoy.weekday()) % 7
        if re.search(r"\b(?:proximo|siguiente)\s*$", prefijo):
            diferencia = diferencia or 7
        if re.search(r"\b(?:ultimo|ultima|pasado|pasada)\b", prefijo) or re.search(
            r"^\s*(?:pasado|pasada|anterior)\b", sufijo
        ):
            diferencia = diferencia - 7
        fechas.add(hoy + timedelta(days=diferencia))

    if len(fechas) == 1:
        return fechas.pop()
    return None


def ajustar_fecha_herramienta(
    fecha_modelo: str | None,
    fecha_solicitada: date,
    *,
    preservar_hora: bool,
) -> str:
    if not fecha_modelo:
        return fecha_solicitada.isoformat()

    try:
        valor = datetime.fromisoformat(fecha_modelo)
    except ValueError:
        try:
            date.fromisoformat(fecha_modelo)
        except ValueError:
            return fecha_solicitada.isoformat()
        return fecha_solicitada.isoformat()

    if not preservar_hora:
        return fecha_solicitada.isoformat()

    valor = valor.replace(
        year=fecha_solicitada.year,
        month=fecha_solicitada.month,
        day=fecha_solicitada.day,
    )
    return valor.isoformat(timespec="seconds")


def tipo_consulta_pendientes(mensaje: str) -> str | None:
    texto = normalizar_texto(mensaje)
    consulta = re.search(
        r"\b(?:hay|tengo|tienes|existe|existen|cuales|que|revisa|revisar|"
        r"ver|muestra|mostrar|lista|listar|dime|consulta|dame|darme|"
        r"puedes|podrias|pasame|ensena)\b",
        texto,
    )
    pendientes = re.search(
        r"\b(?:pendiente|pendientes|por\s+hacer|sin\s+terminar)\b",
        texto,
    )
    if not consulta or not pendientes:
        return None

    if re.search(r"\bhoy\b", texto):
        return "hoy"
    if re.search(
        r"\b(?:semana|semanal|proximos?\s+7\s+dias|"
        r"esta\s+semana|durante\s+la\s+semana)\b",
        texto,
    ):
        return "semana"
    return "todas"


def es_consulta_agenda_semana(mensaje: str) -> bool:
    """Detecta consultas generales sobre actividades de esta semana."""
    texto = normalizar_texto(mensaje)
    consulta = re.search(
        r"\b(?:hay|tengo|tienes|existe|existen|cuales|que|revisa|revisar|"
        r"ver|muestra|mostrar|lista|listar|dime|consulta)\b",
        texto,
    )
    semana = re.search(
        r"\b(?:semana|semanal|proximos?\s+7\s+dias|"
        r"esta\s+semana|durante\s+la\s+semana)\b",
        texto,
    )
    return bool(consulta and semana)


def _convertir_fecha(fecha: str) -> tuple[datetime, bool] | None:
    try:
        valor = datetime.fromisoformat(fecha)
    except ValueError:
        return None

    if valor.tzinfo is None:
        valor = valor.replace(tzinfo=ZONA_HORARIA)
    return valor.astimezone(ZONA_HORARIA), "T" in fecha


def _formatear_fecha(valor: datetime) -> str:
    texto = (
        f"{NOMBRES_DIAS[valor.weekday()]} {valor.day} de {NOMBRES_MESES[valor.month]}"
    )
    if valor.year != datetime.now(ZONA_HORARIA).year:
        texto += f" de {valor.year}"
    return texto


def _formatear_fecha_tarea(tarea: dict) -> str | None:
    inicio_texto = tarea.get("fecha_inicio")
    if not inicio_texto:
        return None

    inicio = _convertir_fecha(inicio_texto)
    if inicio is None:
        return inicio_texto

    inicio_valor, inicio_con_hora = inicio
    texto = _formatear_fecha(inicio_valor)
    if inicio_con_hora:
        texto += f" a las {inicio_valor:%H:%M}"

    fin_texto = tarea.get("fecha_fin")
    if not fin_texto:
        return texto

    fin = _convertir_fecha(fin_texto)
    if fin is None:
        return texto

    fin_valor, fin_con_hora = fin
    if fin_valor.date() == inicio_valor.date():
        if fin_con_hora:
            texto += f" hasta las {fin_valor:%H:%M}"
        return texto

    texto_fin = _formatear_fecha(fin_valor)
    if fin_con_hora:
        texto_fin += f" a las {fin_valor:%H:%M}"
    return f"{texto} hasta el {texto_fin}"


def _formatear_tarea(tarea: dict) -> str:
    nombre = tarea.get("nombre") or "Sin nombre"
    fecha = _formatear_fecha_tarea(tarea)
    return f"{nombre} — {fecha}" if fecha else nombre


def _ordenar_tareas(tareas: list[dict]) -> list[dict]:
    def clave(tarea: dict) -> tuple[bool, datetime, str]:
        fecha_texto = tarea.get("fecha_inicio")
        fecha = _convertir_fecha(fecha_texto) if fecha_texto else None
        if fecha is None:
            return (
                True,
                datetime.max.replace(tzinfo=ZONA_HORARIA),
                (tarea.get("nombre") or "").casefold(),
            )
        return (False, fecha[0], (tarea.get("nombre") or "").casefold())

    return sorted(tareas, key=clave)


def _fecha_completa(fecha: date) -> str:
    return (
        f"{NOMBRES_DIAS[fecha.weekday()]} {fecha.day} de "
        f"{NOMBRES_MESES[fecha.month]} de {fecha.year}"
    )


def formatear_agenda_semana(
    tareas: list[dict],
    hoy: date,
    rango: tuple[date, date] | None = None,
) -> str:
    """Forma una agenda semanal con días calculados desde cada fecha."""
    inicio, fin = rango or (hoy, hoy + timedelta(days=7))
    periodo = f"del {_fecha_completa(inicio)} al {_fecha_completa(fin)}"
    if not tareas:
        return f"No tienes actividades programadas {periodo}."

    lineas = [f"Actividades programadas {periodo}:"]
    for tarea in _ordenar_tareas(tareas):
        detalle = _formatear_tarea(tarea)
        metadatos = [
            f"Estado: {tarea['estado']}" if tarea.get("estado") else None,
            f"Tipo: {tarea['tipo']}" if tarea.get("tipo") else None,
            f"Área: {tarea['area']}" if tarea.get("area") else None,
        ]
        resumen = " · ".join(dato for dato in metadatos if dato)
        if resumen:
            detalle += f" ({resumen})"
        lineas.append(f"- {detalle}")
    return "\n".join(lineas)


def formatear_pendientes(
    tareas: list[dict],
    alcance: str,
    rango: tuple[date, date] | None = None,
) -> str:
    verbo = _verbo_pendientes_semana(rango) if alcance == "semana" else "tienes"
    if not tareas:
        if alcance == "semana" and rango:
            return (
                f"No {verbo} tareas pendientes para la semana del "
                f"{_fecha_completa(rango[0])} al {_fecha_completa(rango[1])}."
            )
        return {
            "hoy": "No tienes tareas pendientes para hoy.",
            "semana": "No tienes tareas pendientes para los próximos siete días.",
        }.get(alcance, "No tienes tareas pendientes en la agenda.")

    ordenadas = _ordenar_tareas(tareas)
    if alcance == "semana":
        return _formatear_pendientes_semana(ordenadas, rango, verbo)

    encabezado = (
        "Tareas pendientes para hoy:"
        if alcance == "hoy"
        else "Tareas pendientes en tu agenda:"
    )
    return "\n".join(
        [encabezado, *(f"- {_formatear_tarea(tarea)}" for tarea in ordenadas)]
    )


def _formatear_pendientes_semana(
    tareas: list[dict],
    rango: tuple[date, date] | None = None,
    verbo: str = "tienes",
) -> str:
    """Agrupa repeticiones diarias y presenta el resumen como una frase."""
    grupos: dict[tuple[str, str | None, str | None], list[tuple[date, dict]]] = {}
    sin_fecha: list[dict] = []
    for tarea in tareas:
        inicio_texto = tarea.get("fecha_inicio")
        inicio = _convertir_fecha(inicio_texto) if inicio_texto else None
        if inicio is None:
            sin_fecha.append(tarea)
            continue
        valor, incluye_hora = inicio
        hora_inicio = valor.strftime("%H:%M") if incluye_hora else None
        fin_texto = tarea.get("fecha_fin")
        fin = _convertir_fecha(fin_texto) if fin_texto else None
        hora_fin = fin[0].strftime("%H:%M") if fin and fin[1] else None
        nombre = tarea.get("nombre") or "Sin nombre"
        grupos.setdefault((nombre, hora_inicio, hora_fin), []).append(
            (valor.date(), tarea)
        )

    segmentos: list[tuple[date, str]] = []
    for (nombre, hora_inicio, hora_fin), ocurrencias in grupos.items():
        ocurrencias.sort(key=lambda item: item[0])
        racha: list[tuple[date, dict]] = []
        for ocurrencia in ocurrencias:
            if racha and ocurrencia[0] == racha[-1][0]:
                segmentos.append(
                    (racha[0][0], _frase_racha(nombre, racha, hora_inicio, hora_fin))
                )
                racha = []
            elif racha and ocurrencia[0] != racha[-1][0] + timedelta(days=1):
                segmentos.append(
                    (racha[0][0], _frase_racha(nombre, racha, hora_inicio, hora_fin))
                )
                racha = []
            racha.append(ocurrencia)
        if racha:
            segmentos.append(
                (racha[0][0], _frase_racha(nombre, racha, hora_inicio, hora_fin))
            )

    for tarea in sin_fecha:
        segmentos.append((date.max, tarea.get("nombre") or "Sin nombre"))
    segmentos.sort(key=lambda item: item[0])
    frases = [texto for _, texto in segmentos]
    periodo = (
        f"la semana del {_fecha_completa(rango[0])} al {_fecha_completa(rango[1])}"
        if rango
        else "los prÃ³ximos siete dÃ­as"
    )
    return (
        f"{verbo.capitalize()} estos pendientes para {periodo}: "
        + _unir_con_y(frases)
        + "."
    )


def _verbo_pendientes_semana(rango: tuple[date, date] | None) -> str:
    if rango is None:
        return "tienes"

    hoy = datetime.now(ZONA_HORARIA).date()
    inicio_actual = hoy - timedelta(days=hoy.weekday())
    fin_actual = inicio_actual + timedelta(days=6)
    if rango[1] < inicio_actual:
        return "tuviste"
    if rango[0] > fin_actual:
        return "tendrás"
    return "tienes"


def _frase_racha(
    nombre: str,
    racha: list[tuple[date, dict]],
    hora_inicio: str | None,
    hora_fin: str | None,
) -> str:
    if len(racha) == 1:
        tarea = racha[0][1]
        fecha = _convertir_fecha(tarea.get("fecha_inicio", ""))
        detalle = _formatear_fecha(fecha[0]) if fecha else ""
        if hora_inicio:
            detalle += f", de {_hora_hablada(hora_inicio)}"
            if hora_fin:
                detalle += f" a {_hora_hablada(hora_fin)}"
            detalle += " h"
        return f"{nombre}, el {detalle}"

    inicio, fin = racha[0][0], racha[-1][0]
    rango = f"{NOMBRES_DIAS[inicio.weekday()]} {inicio.day}"
    if inicio.month != fin.month:
        rango += f" de {NOMBRES_MESES[inicio.month]}"
    rango += f" a {NOMBRES_DIAS[fin.weekday()]} {fin.day} de {NOMBRES_MESES[fin.month]}"
    frase = f"{nombre}, de {rango}"
    if hora_inicio:
        frase += f", de {_hora_hablada(hora_inicio)}"
        if hora_fin:
            frase += f" a {_hora_hablada(hora_fin)}"
        frase += " h"
    return frase


def _hora_hablada(hora: str) -> str:
    valor = datetime.strptime(hora, "%H:%M")
    return str(valor.hour) if valor.minute == 0 else valor.strftime("%H:%M")


def _unir_con_y(frases: list[str]) -> str:
    if len(frases) < 2:
        return frases[0] if frases else ""
    return f"{', '.join(frases[:-1])} y {frases[-1]}"


def extraer_nombre_tarea_para_mover(mensaje: str) -> str | None:
    delimitador = (
        r"(?=\s+(?:(?:quiero|necesito|puedes|muev\w*|cambi\w*)"
        r"|,|$))"
    )
    patrones = (
        rf"\b(?:lo|la)\s+de\s+(.+?){delimitador}",
        (
            rf"\b(?:tarea|evento|actividad)\s+(?:llamada\s+)?"
            rf"(.+?){delimitador}"
        ),
        (
            r"\b(?:mueve|mover|cambia|cambiar|reprograma|reprogramar)"
            r"\s+(?:(?:la\s+|el\s+)?(?:tarea|evento|actividad)\s+)?"
            r"(.+?)\s+"
            r"(?:al|a\s+el|a\s+la|para\s+el|para\s+la)\s+"
            r"(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"
        ),
    )

    for patron in patrones:
        coincidencia = re.search(patron, mensaje, flags=re.IGNORECASE)
        if coincidencia:
            nombre = coincidencia.group(1).strip(" \t\r\n.,!?¿¡\"'")
            if nombre:
                nombre_normalizado = normalizar_texto(nombre)
                if nombre_normalizado in {
                    "tarea",
                    "la tarea",
                    "el evento",
                    "evento",
                    "la actividad",
                    "actividad",
                }:
                    continue
                if re.match(
                    r"^(?:(?:a|al|para|el|este|esta)\s+)?"
                    r"(?:lunes|martes|miercoles|jueves|viernes|"
                    r"sabado|domingo)\b",
                    nombre_normalizado,
                ):
                    continue
                return nombre
    return None


def ajustar_fecha_de_tarea(
    fecha: str,
    dias_desplazamiento: int,
) -> str:
    try:
        valor = datetime.fromisoformat(fecha)
    except ValueError:
        return (
            date.fromisoformat(fecha) + timedelta(days=dias_desplazamiento)
        ).isoformat()

    valor += timedelta(days=dias_desplazamiento)
    return valor.isoformat(timespec="seconds")


def mover_tarea_a_fecha(
    toolbox: Any,
    nombre_tarea: str,
    nueva_fecha: date,
) -> str:
    tarea = toolbox.obtener_tarea_por_nombre(nombre_tarea)
    if tarea.get("error"):
        return (
            f"No encontré una tarea llamada '{nombre_tarea}'. "
            "No modifiqué ninguna tarea."
        )

    fecha_inicio = tarea.get("fecha_inicio")
    if not fecha_inicio:
        return (
            f"La tarea '{tarea.get('nombre') or nombre_tarea}' no tiene "
            "una fecha de inicio. No puedo conservar su horario."
        )

    try:
        inicio_actual = date.fromisoformat(fecha_inicio[:10])
    except ValueError:
        return (
            f"La fecha de inicio de '{tarea.get('nombre') or nombre_tarea}' "
            "no tiene un formato válido; no la modifiqué."
        )

    dias_desplazamiento = (nueva_fecha - inicio_actual).days
    fecha_inicio_nueva = ajustar_fecha_de_tarea(
        fecha_inicio,
        dias_desplazamiento,
    )

    fecha_fin = tarea.get("fecha_fin")
    fecha_fin_nueva = (
        ajustar_fecha_de_tarea(
            fecha_fin,
            dias_desplazamiento,
        )
        if fecha_fin
        else None
    )
    resultado = toolbox.agenda.modificar_tarea_por_nombre(
        nombre_tarea=tarea.get("nombre") or nombre_tarea,
        fecha_inicio=fecha_inicio_nueva,
        fecha_fin=fecha_fin_nueva,
    )
    if "modificada correctamente" not in resultado.casefold():
        return resultado

    hora_inicio = fecha_inicio[11:16] if "T" in fecha_inicio else None
    hora_fin = fecha_fin[11:16] if fecha_fin and "T" in fecha_fin else None
    horario = (
        f" Conservé el horario {hora_inicio}{f'–{hora_fin}' if hora_fin else ''}."
        if hora_inicio
        else ""
    )
    return f"{resultado} La nueva fecha es {nueva_fecha.isoformat()}.{horario}"


def manejar_solicitud_mover(
    toolbox: Any,
    estado: GuardState,
    mensaje: str,
    hoy: date,
) -> str | None:
    texto = normalizar_texto(mensaje)
    tiene_intencion_mover = bool(
        re.search(
            r"\b(?:mueve|mover|muevas|muevelo|muevela|cambia|cambiar|"
            r"cambies|reprograma|reprogramar|pasar|pasa)\b",
            texto,
        )
    )
    fecha_destino = resolver_fecha_usuario(mensaje, hoy)

    if estado.pending_move is not None:
        if fecha_destino is not None and tiene_intencion_mover:
            estado.pending_move["fecha"] = fecha_destino
        nombre_tarea = extraer_nombre_tarea_para_mover(mensaje)
        if not nombre_tarea and not tiene_intencion_mover:
            nombre_tarea = mensaje.strip(" \t\r\n.,!?¿¡\"'")

        if nombre_tarea:
            if fecha_destino is None:
                fecha_destino = estado.pending_move.get("fecha")
            if fecha_destino is not None:
                estado.pending_move = None
                return mover_tarea_a_fecha(
                    toolbox,
                    nombre_tarea,
                    fecha_destino,
                )

        if fecha_destino is not None:
            return "¿Qué tarea quieres mover a esa fecha?"
        return None

    if not tiene_intencion_mover or fecha_destino is None:
        return None

    nombre_tarea = extraer_nombre_tarea_para_mover(mensaje)
    if not nombre_tarea:
        estado.pending_move = {"fecha": fecha_destino}
        return "¿Qué tarea quieres mover a ese día?"

    return mover_tarea_a_fecha(toolbox, nombre_tarea, fecha_destino)


def es_intencion_financiera(mensaje: str) -> bool:
    texto = normalizar_texto(mensaje)
    return bool(
        re.search(
            r"\b(?:gasto|gaste|gastar|gastos|ingreso|ingrese|ingresado|"
            r"ingresos|presupuesto|finanzas|financiero|financiera|balance|"
            r"neto|ahorro|movimiento|movimientos|cobro|cobre|recibi|pague|"
            r"pagar|compre|sueldo|nomina)\b",
            texto,
        )
    )


def es_afirmacion_financiera(mensaje: str) -> bool:
    texto = normalizar_texto(mensaje).strip(" .!?¿¡\"'")
    if re.search(r"\b(?:pero|mejor|sin embargo)\b", texto):
        return False
    return bool(
        re.match(
            r"^(?:si|sip|confirmo|confirmar|ok|vale|aceptar|hazlo|adelante|"
            r"exacto|correcto|esta bien)"
            r"(?:[,.]?\s*(?:por favor|gracias|hazlo|confirmo|confirmar|"
            r"adelante|si|ok))?[\s.!?]*$",
            texto,
        )
    )


def es_negacion_financiera(mensaje: str) -> bool:
    texto = normalizar_texto(mensaje).strip(" .!?¿¡\"'")
    return bool(
        re.match(
            r"^(?:no|nope|cancelar|cancela|mejor no|olvida|olvidalo|"
            r"no lo hagas)(?:[,.]?\s*(?:gracias|mejor no|olvida))?[\s.!?]*$",
            texto,
        )
    )


def manejar_confirmacion_financiera(toolbox, mensaje: str) -> str | None:
    pendiente = getattr(toolbox, "pending_finance", None)
    if not pendiente:
        return None

    if es_negacion_financiera(mensaje):
        toolbox.pending_finance = None
        return "Cancelado. No modifiqué ningún movimiento."

    if not es_afirmacion_financiera(mensaje):
        toolbox.pending_finance = None
        return None

    resultado = toolbox.confirmar_accion_financiera()
    if resultado is None:
        return "No había ninguna corrección pendiente."

    if "error" in resultado:
        return f"No pude completar la acción: {resultado['error']}"

    movimiento = resultado.get("movimiento", {})
    concepto = movimiento.get("concepto") or pendiente.get("concepto") or ""
    monto = movimiento.get("monto_centavos", 0) / 100
    verbo = "corregí" if pendiente.get("accion") == "corregir" else "eliminé"
    return (
        f"Listo, {verbo} el movimiento '{concepto}' por ${monto:.2f} MXN. "
        f"Sincronización: {resultado.get('sync', 'desconocida')}."
    )
