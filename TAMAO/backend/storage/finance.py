import uuid
from datetime import datetime, timezone

from backend.storage.database import connection, initialize


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize(fila) -> dict:
    return {
        "id": fila["id"],
        "tipo": fila["tipo"],
        "monto_centavos": fila["monto_centavos"],
        "moneda": fila["moneda"],
        "categoria": fila["categoria"],
        "concepto": fila["concepto"],
        "descripcion": fila["descripcion"],
        "fecha": fila["fecha"],
        "creado_en": fila["creado_en"],
        "actualizado_en": fila["actualizado_en"],
        "notion_page_id": fila["notion_page_id"],
        "sync_state": fila["sync_state"],
        "sync_error": fila["sync_error"],
        "archivado": bool(fila["archivado"]),
        "fingerprint": fila["fingerprint"],
        "origen": fila["origen"],
        "banco": fila["banco"],
        "cuenta": fila["cuenta"],
        "referencia": fila["referencia"],
        "importado_en": fila["importado_en"],
    }


def get_transaction(transaction_id: str) -> dict | None:
    initialize()
    with connection() as conn:
        fila = conn.execute(
            "SELECT * FROM finance_transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()
    return _serialize(fila) if fila else None


def find_by_reference(banco: str, cuenta: str, referencia: str) -> dict | None:
    if not referencia:
        return None
    initialize()
    with connection() as conn:
        fila = conn.execute(
            """
            SELECT * FROM finance_transactions
            WHERE banco = ? AND cuenta = ? AND referencia = ?
            ORDER BY archivado, creado_en
            LIMIT 1
            """,
            (banco, cuenta, referencia),
        ).fetchone()
    return _serialize(fila) if fila else None


def find_by_fingerprint(fingerprint: str) -> dict | None:
    if not fingerprint:
        return None
    initialize()
    with connection() as conn:
        fila = conn.execute(
            """
            SELECT * FROM finance_transactions
            WHERE fingerprint = ?
            ORDER BY archivado, creado_en
            LIMIT 1
            """,
            (fingerprint,),
        ).fetchone()
    return _serialize(fila) if fila else None


def create_transaction(**datos) -> dict:
    initialize()
    ahora = _now()
    transaction_id = str(datos.get("id") or uuid.uuid4())
    origen = str(datos.get("origen") or "manual")
    importado_en = datos.get("importado_en") or (ahora if origen != "manual" else None)

    with connection() as conn:
        conn.execute(
            """
            INSERT INTO finance_transactions (
                id, tipo, monto_centavos, moneda, categoria, concepto,
                descripcion, fecha, creado_en, actualizado_en, sync_state,
                fingerprint, origen, banco, cuenta, referencia, importado_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pendiente', ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction_id,
                datos["tipo"],
                int(datos["monto_centavos"]),
                datos.get("moneda") or "MXN",
                datos.get("categoria") or "Otros",
                datos["concepto"].strip(),
                (datos.get("descripcion") or "").strip(),
                datos["fecha"],
                ahora,
                ahora,
                datos.get("fingerprint") or None,
                origen,
                datos.get("banco") or "",
                datos.get("cuenta") or "",
                datos.get("referencia") or "",
                importado_en,
            ),
        )
    return get_transaction(transaction_id)


def list_transactions(
    tipo: str | None = None,
    categoria: str | None = None,
    fecha_desde: str | None = None,
    fecha_hasta: str | None = None,
    limite: int | None = None,
    include_archived: bool = False,
) -> list[dict]:
    initialize()
    condiciones = []
    valores: list = []

    if not include_archived:
        condiciones.append("archivado = 0")
    if tipo:
        condiciones.append("tipo = ?")
        valores.append(tipo)
    if categoria:
        condiciones.append("categoria = ?")
        valores.append(categoria)
    if fecha_desde:
        condiciones.append("fecha >= ?")
        valores.append(fecha_desde)
    if fecha_hasta:
        valores.append(fecha_hasta)
        condiciones.append("fecha <= ?")

    consulta = "SELECT * FROM finance_transactions"
    if condiciones:
        consulta += " WHERE " + " AND ".join(condiciones)
    consulta += " ORDER BY fecha DESC, creado_en DESC"
    if limite is not None:
        consulta += " LIMIT ?"
        valores.append(limite)

    with connection() as conn:
        filas = conn.execute(consulta, valores).fetchall()
    return [_serialize(fila) for fila in filas]


def update_transaction(transaction_id: str, **cambios) -> dict | None:
    initialize()
    actual = get_transaction(transaction_id)
    if actual is None:
        return None

    campos = (
        "tipo",
        "monto_centavos",
        "moneda",
        "categoria",
        "concepto",
        "descripcion",
        "fecha",
        "fingerprint",
    )
    valores = {}
    for campo in campos:
        if campo in cambios and cambios[campo] is not None:
            valores[campo] = cambios[campo]

    if not valores:
        return actual

    modificable = any(str(actual[campo]) != str(valores[campo]) for campo in valores)
    if modificable:
        valores["sync_state"] = "pendiente"
        valores["sync_error"] = ""
    valores["actualizado_en"] = _now()

    asignaciones = ", ".join(f"{campo} = ?" for campo in valores)
    consulta = f"UPDATE finance_transactions SET {asignaciones} WHERE id = ?"
    with connection() as conn:
        conn.execute(consulta, (*valores.values(), transaction_id))
    return get_transaction(transaction_id)


def archive_transaction(transaction_id: str) -> dict | None:
    initialize()
    with connection() as conn:
        cursor = conn.execute(
            """
            UPDATE finance_transactions
            SET archivado = 1,
                sync_state = 'pendiente_eliminacion',
                sync_error = '',
                actualizado_en = ?
            WHERE id = ?
            """,
            (_now(), transaction_id),
        )
        if not cursor.rowcount:
            return None
    return get_transaction(transaction_id)


def pending_sync() -> list[dict]:
    initialize()
    with connection() as conn:
        filas = conn.execute(
            """
            SELECT * FROM finance_transactions
            WHERE sync_state IN ('pendiente', 'pendiente_eliminacion')
            ORDER BY creado_en
            """
        ).fetchall()
    return [_serialize(fila) for fila in filas]


def mark_synced(transaction_id: str, notion_page_id: str | None) -> None:
    initialize()
    with connection() as conn:
        conn.execute(
            """
            UPDATE finance_transactions
            SET sync_state = 'sincronizado',
                sync_error = '',
                notion_page_id = ?
            WHERE id = ?
            """,
            (notion_page_id, transaction_id),
        )


def mark_sync_error(transaction_id: str, error: str) -> None:
    initialize()
    with connection() as conn:
        conn.execute(
            """
            UPDATE finance_transactions
            SET sync_state = CASE
                    WHEN archivado = 1 THEN 'pendiente_eliminacion'
                    ELSE 'pendiente'
                END,
                sync_error = ?
            WHERE id = ?
            """,
            (str(error)[:500], transaction_id),
        )
