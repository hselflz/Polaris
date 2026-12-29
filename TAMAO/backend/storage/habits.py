import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.storage.database import connection, initialize

TIME_ZONE = ZoneInfo("America/Mexico_City")


def _now() -> str:
    return datetime.now(TIME_ZONE).isoformat()


def _today() -> date:
    return datetime.now(TIME_ZONE).date()


def list_habits(include_archived: bool = False) -> list[dict]:
    initialize()
    consulta = "SELECT * FROM habits"
    if not include_archived:
        consulta += " WHERE archivado = 0"
    consulta += " ORDER BY fecha_creacion, nombre"

    with connection() as conn:
        filas = conn.execute(consulta).fetchall()
    return [_serialize(fila) for fila in filas]


def _serialize(fila) -> dict:
    return {
        "id": fila["id"],
        "nombre": fila["nombre"],
        "descripcion": fila["descripcion"],
        "frecuencia": fila["frecuencia"],
        "fecha_creacion": fila["fecha_creacion"],
        "archivado": bool(fila["archivado"]),
    }


def get_habit(habit_id: str) -> dict | None:
    initialize()
    with connection() as conn:
        fila = conn.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
    return _serialize(fila) if fila else None


def create_habit(
    nombre: str,
    descripcion: str = "",
    frecuencia: str = "diaria",
    habit_id: str | None = None,
    fecha_creacion: str | None = None,
) -> dict:
    initialize()
    habit = {
        "id": habit_id or str(uuid.uuid4()),
        "nombre": nombre.strip(),
        "descripcion": descripcion.strip(),
        "frecuencia": frecuencia.strip() or "diaria",
        "fecha_creacion": fecha_creacion or _now(),
        "archivado": False,
    }

    with connection() as conn:
        conn.execute(
            """
            INSERT INTO habits (
                id, nombre, descripcion, frecuencia, fecha_creacion, archivado
            ) VALUES (?, ?, ?, ?, ?, 0)
            """,
            (
                habit["id"],
                habit["nombre"],
                habit["descripcion"],
                habit["frecuencia"],
                habit["fecha_creacion"],
            ),
        )
    return habit


def update_habit(
    habit_id: str,
    nombre: str | None = None,
    descripcion: str | None = None,
    frecuencia: str | None = None,
) -> dict | None:
    initialize()
    actual = get_habit(habit_id)
    if actual is None:
        return None

    datos = {
        "nombre": nombre.strip() if nombre is not None else actual["nombre"],
        "descripcion": (
            descripcion.strip() if descripcion is not None else actual["descripcion"]
        ),
        "frecuencia": (
            frecuencia.strip() or actual["frecuencia"]
            if frecuencia is not None
            else actual["frecuencia"]
        ),
    }

    with connection() as conn:
        conn.execute(
            """
            UPDATE habits
            SET nombre = ?, descripcion = ?, frecuencia = ?
            WHERE id = ?
            """,
            (datos["nombre"], datos["descripcion"], datos["frecuencia"], habit_id),
        )
    return get_habit(habit_id)


def set_archived(habit_id: str, archivado: bool) -> dict | None:
    initialize()
    with connection() as conn:
        conn.execute(
            "UPDATE habits SET archivado = ? WHERE id = ?",
            (int(archivado), habit_id),
        )
    return get_habit(habit_id)


def delete_habit(habit_id: str) -> bool:
    initialize()
    with connection() as conn:
        cursor = conn.execute("DELETE FROM habits WHERE id = ?", (habit_id,))
    return cursor.rowcount > 0


def set_completion(habit_id: str, fecha: date | str, completado: bool) -> dict:
    initialize()
    dia = fecha.isoformat() if isinstance(fecha, date) else str(fecha)

    with connection() as conn:
        if completado:
            conn.execute(
                """
                INSERT INTO habit_completions (habit_id, fecha, completado_en)
                VALUES (?, ?, ?)
                ON CONFLICT(habit_id, fecha) DO NOTHING
                """,
                (habit_id, dia, _now()),
            )
        else:
            conn.execute(
                "DELETE FROM habit_completions WHERE habit_id = ? AND fecha = ?",
                (habit_id, dia),
            )

    return {"habit_id": habit_id, "fecha": dia, "completado": completado}


def completions(habit_id: str) -> list[dict]:
    initialize()
    with connection() as conn:
        filas = conn.execute(
            """
            SELECT fecha, completado_en
            FROM habit_completions
            WHERE habit_id = ?
            ORDER BY fecha
            """,
            (habit_id,),
        ).fetchall()
    return [dict(fila) for fila in filas]


def stats(habit_id: str, hoy: date | None = None) -> dict:
    habito = get_habit(habit_id)
    if habito is None:
        return {
            "completados": 0,
            "dias": 0,
            "porcentaje": 0,
            "racha_actual": 0,
            "racha_maxima": 0,
        }

    dias_completados = {
        date.fromisoformat(item["fecha"]) for item in completions(habit_id)
    }
    inicio = date.fromisoformat(habito["fecha_creacion"][:10])
    fin = hoy or _today()
    total_dias = max((fin - inicio).days + 1, 1)

    racha_actual = 0
    dia = fin
    while dia in dias_completados:
        racha_actual += 1
        dia -= timedelta(days=1)

    racha_maxima = 0
    racha = 0
    anterior: date | None = None
    for dia in sorted(dias_completados):
        if anterior and (dia - anterior).days == 1:
            racha += 1
        else:
            racha = 1
        racha_maxima = max(racha_maxima, racha)
        anterior = dia

    return {
        "completados": len(dias_completados),
        "dias": total_dias,
        "porcentaje": round(len(dias_completados) / total_dias * 100),
        "racha_actual": racha_actual,
        "racha_maxima": racha_maxima,
    }
