from datetime import datetime, timezone

from backend.storage.database import connection, initialize

_SNAPSHOT_FIELDS = (
    "nombre",
    "estado",
    "fecha_inicio",
    "fecha_fin",
    "tipo",
    "area",
    "descripcion",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def observe(tareas: list[dict]) -> None:
    initialize()
    ahora = _now()

    with connection() as conn:
        for tarea in tareas:
            task_id = str(tarea.get("id") or "")
            if not task_id:
                continue

            anterior = conn.execute(
                "SELECT * FROM task_events WHERE task_id = ? ORDER BY id DESC LIMIT 1",
                (task_id,),
            ).fetchone()

            valores = tuple(str(tarea.get(campo) or "") for campo in _SNAPSHOT_FIELDS)
            if anterior and all(
                anterior[campo] == valor
                for campo, valor in zip(_SNAPSHOT_FIELDS, valores)
            ):
                continue

            creado_en = anterior["creado_en"] if anterior else ahora
            completado_en = anterior["completado_en"] if anterior else None
            estado = str(tarea.get("estado") or "").lower()
            estado_anterior = str(anterior["estado"] or "").lower() if anterior else ""
            if (
                anterior
                and "complet" in estado
                and "complet" not in estado_anterior
                and not completado_en
            ):
                completado_en = ahora

            conn.execute(
                """
                INSERT INTO task_events (
                    task_id, nombre, estado, fecha_inicio, fecha_fin,
                    tipo, area, descripcion, observado_en, creado_en, completado_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    *valores,
                    ahora,
                    creado_en,
                    completado_en,
                ),
            )


def history(task_id: str) -> list[dict]:
    initialize()
    with connection() as conn:
        filas = conn.execute(
            "SELECT * FROM task_events WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
    return [dict(fila) for fila in filas]


def all_events() -> list[dict]:
    initialize()
    with connection() as conn:
        filas = conn.execute("SELECT * FROM task_events ORDER BY id").fetchall()
    return [dict(fila) for fila in filas]


def first_seen(task_id: str) -> str | None:
    eventos = history(task_id)
    return eventos[0]["creado_en"] if eventos else None


def completed_at(task_id: str) -> str | None:
    eventos = history(task_id)
    for evento in reversed(eventos):
        if evento["completado_en"]:
            return evento["completado_en"]
    return None
