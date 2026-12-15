import json
from datetime import datetime, timezone

from backend.providers.base import Message, ToolCall
from backend.storage.database import connection, initialize


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def guardar_sesion(
    session_id: str,
    provider: str,
    model: str,
    messages: list[Message],
) -> None:
    initialize()
    ahora = _ahora()
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO chat_sessions (id, provider, model, creado_en, actualizado_en)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                provider = excluded.provider,
                model = excluded.model,
                actualizado_en = excluded.actualizado_en
            """,
            (session_id, provider, model, ahora, ahora),
        )
        conn.execute(
            "DELETE FROM chat_messages WHERE session_id = ?",
            (session_id,),
        )
        for orden, message in enumerate(messages):
            if message.role == "system":
                continue
            tool_calls = json.dumps(
                [
                    {
                        "id": call.id,
                        "name": call.name,
                        "arguments": call.arguments,
                        "provider_data": call.provider_data,
                    }
                    for call in message.tool_calls
                ],
                ensure_ascii=False,
            )
            conn.execute(
                """
                INSERT INTO chat_messages
                    (session_id, orden, role, content, tool_calls, tool_call_id, name)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    orden,
                    message.role,
                    message.content,
                    tool_calls,
                    message.tool_call_id,
                    message.name,
                ),
            )


def cargar_sesion(session_id: str) -> dict | None:
    initialize()
    with connection() as conn:
        fila = conn.execute(
            "SELECT id, provider, model FROM chat_sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if fila is None:
            return None
        mensajes = [
            _mensaje_desde_fila(mensaje)
            for mensaje in conn.execute(
                """
                SELECT role, content, tool_calls, tool_call_id, name
                FROM chat_messages
                WHERE session_id = ?
                ORDER BY orden
                """,
                (session_id,),
            ).fetchall()
        ]
    return {
        "id": fila["id"],
        "provider": fila["provider"],
        "model": fila["model"],
        "messages": mensajes,
    }


def listar_sesiones() -> list[dict]:
    initialize()
    with connection() as conn:
        filas = conn.execute(
            """
            SELECT
                s.id,
                s.provider,
                s.model,
                s.actualizado_en,
                (
                    SELECT m.content
                    FROM chat_messages AS m
                    WHERE m.session_id = s.id AND m.role = 'user'
                    ORDER BY m.orden DESC
                    LIMIT 1
                ) AS preview
            FROM chat_sessions AS s
            ORDER BY s.actualizado_en DESC
            """
        ).fetchall()
    return [
        {
            "id": fila["id"],
            "provider": fila["provider"],
            "model": fila["model"],
            "actualizado_en": fila["actualizado_en"],
            "preview": fila["preview"] or "Nueva conversación",
        }
        for fila in filas
    ]


def eliminar_sesion(session_id: str) -> None:
    initialize()
    with connection() as conn:
        conn.execute(
            "DELETE FROM chat_messages WHERE session_id = ?",
            (session_id,),
        )
        conn.execute(
            "DELETE FROM chat_sessions WHERE id = ?",
            (session_id,),
        )


def _mensaje_desde_fila(fila) -> Message:
    datos = fila["tool_calls"]
    tool_calls: list[ToolCall] = []
    if datos:
        for llamada in json.loads(datos):
            tool_calls.append(
                ToolCall(
                    id=llamada["id"],
                    name=llamada["name"],
                    arguments=llamada.get("arguments", {}),
                    provider_data=llamada.get("provider_data", {}),
                )
            )
    return Message(
        role=fila["role"],
        content=fila["content"],
        tool_calls=tool_calls,
        tool_call_id=fila["tool_call_id"],
        name=fila["name"],
    )
