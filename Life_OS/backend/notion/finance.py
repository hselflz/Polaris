from backend.notion import client


class NotionFinanceSync:
    """Espejo de movimientos financieros en la base FINANZAS Lite."""

    def __init__(self) -> None:
        self._database_id: str | None = None

    def _database(self) -> str:
        if self._database_id is None:
            self._database_id = client.asegurar_database_finanzas()
        return self._database_id

    def sincronizar(self, movimiento: dict) -> str | None:
        database_id = self._database()
        page_id = movimiento.get("notion_page_id") or ""
        if not page_id:
            page_id = client.buscar_movimiento_financiero(
                database_id,
                movimiento["id"],
            )

        if movimiento.get("archivado"):
            if page_id:
                client.archivar_movimiento_financiero(page_id)
            return page_id

        if page_id:
            client.actualizar_movimiento_financiero(page_id, movimiento)
        else:
            page_id = client.crear_movimiento_financiero(database_id, movimiento)
        return page_id
