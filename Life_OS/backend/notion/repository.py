from backend.notion import client


class NotionAgendaRepository:
    """Implementación de agenda respaldada por una base de datos de Notion."""

    def __init__(self, database_id: str, nombre: str = "AGENDA Lite") -> None:
        self._database_id = database_id
        self._nombre = nombre

    @property
    def label(self) -> str:
        return self._nombre

    def crear_tarea(self, **datos) -> str:
        return client.crear_tarea(database_id=self._database_id, **datos)

    def obtener_tarea_por_nombre(self, nombre_tarea: str) -> dict:
        return client.obtener_tarea_por_nombre(self._database_id, nombre_tarea)

    def obtener_tarea_por_id(self, task_id: str) -> dict:
        return client.obtener_tarea_por_id(task_id)

    def modificar_tarea_por_nombre(self, nombre_tarea: str, **cambios) -> str:
        return client.modificar_tarea_por_nombre(
            self._database_id, nombre_tarea, **cambios
        )

    def modificar_tarea_por_id(self, task_id: str, **cambios) -> str:
        return client.modificar_tarea_por_id(task_id, **cambios)

    def eliminar_tarea_por_nombre(self, nombre_tarea: str) -> str:
        return client.eliminar_tarea_por_nombre(self._database_id, nombre_tarea)

    def obtener_tareas_semana(self) -> list[dict]:
        return client.obtener_tareas_semana(self._database_id)

    def obtener_tareas_rango(
        self,
        fecha_desde: str,
        fecha_hasta: str,
    ) -> list[dict]:
        return client.obtener_tareas_rango(
            self._database_id,
            fecha_desde,
            fecha_hasta,
        )

    def obtener_tareas_pendientes(self) -> list[dict]:
        return client.obtener_tareas_pendientes(self._database_id)

    def obtener_tareas_todas(self) -> list[dict]:
        return client.obtener_tareas_todas(self._database_id)
