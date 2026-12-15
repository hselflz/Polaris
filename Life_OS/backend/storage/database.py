import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from desktop.paths import app_data_dir


def database_path() -> Path:
    override = os.getenv("LIFEOS_DB_PATH")
    path = Path(override) if override else app_data_dir() / "lifeos.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(database_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize() -> None:
    with connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS task_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                nombre TEXT NOT NULL,
                estado TEXT,
                fecha_inicio TEXT,
                fecha_fin TEXT,
                tipo TEXT,
                area TEXT,
                descripcion TEXT,
                observado_en TEXT NOT NULL,
                creado_en TEXT NOT NULL,
                completado_en TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_task_events_task_id
                ON task_events(task_id);
            CREATE INDEX IF NOT EXISTS idx_task_events_observado
                ON task_events(observado_en);
            CREATE TABLE IF NOT EXISTS habits (
                id TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                descripcion TEXT NOT NULL DEFAULT '',
                frecuencia TEXT NOT NULL DEFAULT 'diaria',
                fecha_creacion TEXT NOT NULL,
                archivado INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS habit_completions (
                habit_id TEXT NOT NULL,
                fecha TEXT NOT NULL,
                completado_en TEXT NOT NULL,
                PRIMARY KEY (habit_id, fecha),
                FOREIGN KEY (habit_id) REFERENCES habits(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_habit_completions_fecha
                ON habit_completions(fecha);
            CREATE TABLE IF NOT EXISTS finance_transactions (
                id TEXT PRIMARY KEY,
                tipo TEXT NOT NULL CHECK (tipo IN ('gasto', 'ingreso')),
                monto_centavos INTEGER NOT NULL CHECK (monto_centavos > 0),
                moneda TEXT NOT NULL DEFAULT 'MXN',
                categoria TEXT NOT NULL,
                concepto TEXT NOT NULL,
                descripcion TEXT NOT NULL DEFAULT '',
                fecha TEXT NOT NULL,
                creado_en TEXT NOT NULL,
                actualizado_en TEXT NOT NULL,
                notion_page_id TEXT,
                sync_state TEXT NOT NULL DEFAULT 'pendiente',
                sync_error TEXT NOT NULL DEFAULT '',
                archivado INTEGER NOT NULL DEFAULT 0,
                fingerprint TEXT,
                origen TEXT NOT NULL DEFAULT 'manual',
                banco TEXT NOT NULL DEFAULT '',
                cuenta TEXT NOT NULL DEFAULT '',
                referencia TEXT NOT NULL DEFAULT '',
                importado_en TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_finance_fecha
                ON finance_transactions(fecha);
            CREATE INDEX IF NOT EXISTS idx_finance_tipo
                ON finance_transactions(tipo);
            CREATE INDEX IF NOT EXISTS idx_finance_sync
                ON finance_transactions(sync_state);
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                creado_en TEXT NOT NULL,
                actualizado_en TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                session_id TEXT NOT NULL,
                orden INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                tool_calls TEXT NOT NULL DEFAULT '',
                tool_call_id TEXT,
                name TEXT,
                PRIMARY KEY (session_id, orden),
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );
            """
        )
        _migrar_finanzas(conn)


def _migrar_finanzas(conn: sqlite3.Connection) -> None:
    columnas = {
        fila["name"]
        for fila in conn.execute("PRAGMA table_info(finance_transactions)").fetchall()
    }
    nuevas = {
        "fingerprint": "TEXT",
        "origen": "TEXT NOT NULL DEFAULT 'manual'",
        "banco": "TEXT NOT NULL DEFAULT ''",
        "cuenta": "TEXT NOT NULL DEFAULT ''",
        "referencia": "TEXT NOT NULL DEFAULT ''",
        "importado_en": "TEXT",
    }
    for nombre, definicion in nuevas.items():
        if nombre not in columnas:
            conn.execute(
                f"ALTER TABLE finance_transactions ADD COLUMN {nombre} {definicion}"
            )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_referencia
            ON finance_transactions(banco, cuenta, referencia)
        """
    )
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_finance_fingerprint
            ON finance_transactions(fingerprint)
            WHERE fingerprint IS NOT NULL AND archivado = 0
        """
    )
