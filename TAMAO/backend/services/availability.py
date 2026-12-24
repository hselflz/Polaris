from datetime import date, datetime
from zoneinfo import ZoneInfo

TIME_ZONE = ZoneInfo("America/Mexico_City")


def _momento(valor: str | None) -> datetime | None:
    if not valor:
        return None
    texto = str(valor)
    if "T" not in texto:
        return None
    try:
        momento = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if momento.tzinfo is None:
        return momento.replace(tzinfo=TIME_ZONE)
    return momento.astimezone(TIME_ZONE)


def _completada(tarea: dict) -> bool:
    return "complet" in str(tarea.get("estado") or "").casefold()


def _formato(momento: datetime) -> str:
    return momento.isoformat(timespec="minutes")


def consultar_disponibilidad(
    fecha: str,
    duracion_minutos: int,
    tareas: list[dict],
) -> dict:
    try:
        dia = date.fromisoformat(fecha)
    except ValueError as error:
        raise ValueError("La fecha no tiene un formato válido (YYYY-MM-DD).") from error

    duracion = int(duracion_minutos)
    if duracion <= 0:
        raise ValueError("La duración debe ser mayor a cero.")

    intervalos = []
    ignoradas = []

    for tarea in tareas:
        if _completada(tarea):
            continue
        inicio = _momento(tarea.get("fecha_inicio"))
        fin = _momento(tarea.get("fecha_fin"))
        if inicio is None or fin is None:
            ignoradas.append(
                {
                    "nombre": tarea.get("nombre", ""),
                    "motivo": "No tiene horario de inicio y fin conocido.",
                }
            )
            continue
        if inicio.date() != dia or fin.date() != dia or fin <= inicio:
            continue
        intervalos.append((inicio, fin, str(tarea.get("nombre") or "")))

    intervalos.sort(key=lambda item: item[0])
    brechas = []

    for anterior, siguiente in zip(intervalos, intervalos[1:]):
        inicio_brecha = anterior[1]
        fin_brecha = siguiente[0]
        minutos = int((fin_brecha - inicio_brecha).total_seconds() // 60)
        if minutos >= duracion:
            brechas.append(
                {
                    "inicio": _formato(inicio_brecha),
                    "fin": _formato(fin_brecha),
                    "minutos": minutos,
                    "despues_de": anterior[2],
                    "antes_de": siguiente[2],
                }
            )

    insuficiente = len(intervalos) < 2
    notas = []
    if insuficiente:
        notas.append(
            "No hay suficientes actividades con horario conocido para "
            "delimitar brechas reales en esa fecha."
        )
    if ignoradas:
        notas.append(
            "Se ignoraron actividades sin horario completo; no se asumió "
            "que ese tiempo esté disponible."
        )
    if not brechas and not insuficiente:
        notas.append(
            "No hay brechas entre actividades que cubran la duración solicitada."
        )

    return {
        "fecha": dia.isoformat(),
        "duracion_minutos": duracion,
        "zona_horaria": "America/Mexico_City",
        "disponible": bool(brechas),
        "insuficiente_informacion": insuficiente,
        "brechas": brechas,
        "actividades_consideradas": [
            {"nombre": nombre, "inicio": _formato(inicio), "fin": _formato(fin)}
            for inicio, fin, nombre in intervalos
        ],
        "actividades_ignoradas": ignoradas,
        "notas": notas,
    }
