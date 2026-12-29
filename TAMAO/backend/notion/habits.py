from datetime import date, datetime
from backend.notion import client
from backend.storage import habits as habit_store
from backend.storage.habits import TIME_ZONE


class NotionHabitSync:
    """Replica la creación de hábitos en la base HABITOS Lite."""

    def __init__(self) -> None:
        self._database_id: str | None = None

    def _database(self) -> str:
        if self._database_id is None:
            self._database_id = client.asegurar_database_habitos()
        return self._database_id

    def sincronizar(self, habito: dict) -> str:
        return client.crear_habito(self._database(), habito)

    def importar(self) -> int:
        importados = 0
        for remoto in client.obtener_habitos(self._database()):
            habito = client.serializar_habito_notion(remoto)
            if habito["archivado"] or not habito["nombre"]:
                continue

            habit_id = habito["id"] or habito["page_id"]
            if not habit_store.get_habit(habit_id):
                fecha = habito["fecha_creacion"] or None
                habit_store.create_habit(
                    nombre=habito["nombre"],
                    descripcion=habito["descripcion"],
                    frecuencia=habito["frecuencia"],
                    habit_id=habit_id,
                    fecha_creacion=fecha,
                )
                if not habito["id"]:
                    client.actualizar_id_local_habito(remoto["id"], habit_id)
                importados += 1
            if habito["cumplido_hoy"]:
                hoy = datetime.now(TIME_ZONE).date()
                ultimo = None
                if habito["ultimo_cumplimiento"]:
                    try:
                        ultimo = date.fromisoformat(habito["ultimo_cumplimiento"][:10])
                    except ValueError:
                        ultimo = None

                editado = None
                if habito["editado_en"]:
                    try:
                        editado = datetime.fromisoformat(
                            habito["editado_en"].replace("Z", "+00:00")
                        ).astimezone(TIME_ZONE).date()
                    except ValueError:
                        editado = None

                # La casilla permanece marcada durante el día. Si quedó
                # marcada de ayer, se libera para el siguiente cumplimiento.
                if ultimo and ultimo < hoy and editado != hoy:
                    client.marcar_cumplido_hoy(remoto["id"], False)
                    continue

                habit_store.set_completion(
                    habit_id,
                    hoy,
                    True,
                )
                if ultimo != hoy:
                    client.actualizar_ultimo_cumplimiento(
                        remoto["id"],
                        hoy.isoformat(),
                    )
        return importados

    def archivar(self, habito: dict) -> None:
        page_id = client.buscar_habito(self._database(), habito["id"])
        if page_id:
            client.archivar_habito(page_id)
