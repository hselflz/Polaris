from datetime import date

from backend.notion.habits import NotionHabitSync
from backend.storage import habits as habit_store


class HabitService:
    """Operaciones de hábitos sobre el almacenamiento local."""

    def __init__(self, syncer=None) -> None:
        self._syncer = syncer if syncer is not None else NotionHabitSync()

    def list_habits(self) -> list[dict]:
        try:
            self._syncer.importar()
        except Exception:
            # Notion es un espejo externo; la vista local sigue disponible.
            pass
        resultado = []
        for habito in habit_store.list_habits():
            stats = habit_store.stats(habito["id"])
            resultado.append({**habito, "estadisticas": stats})
        return resultado

    def create_habit(self, **datos) -> dict:
        habito = habit_store.create_habit(**datos)
        try:
            self._syncer.sincronizar(habito)
            estado = "sincronizado con Notion"
        except Exception as error:  # noqa: BLE001
            estado = f"pendiente de sincronizar: {error}"
        return {**habito, "sync": estado}

    def update_habit(self, habit_id: str, **datos) -> dict | None:
        return habit_store.update_habit(habit_id, **datos)

    def set_archived(self, habit_id: str, archivado: bool) -> dict | None:
        return habit_store.set_archived(habit_id, archivado)

    def delete_habit(self, habit_id: str) -> bool:
        habito = habit_store.get_habit(habit_id)
        if habito is None:
            return False
        try:
            self._syncer.archivar(habito)
        except Exception:
            # El archivado local no depende de la disponibilidad de Notion.
            pass
        finally:
            # La eliminación de la interfaz es un archivado reversible.
            habit_store.set_archived(habit_id, True)
        return True

    def set_completion(
        self,
        habit_id: str,
        fecha: date | str,
        completado: bool,
    ) -> dict:
        return habit_store.set_completion(habit_id, fecha, completado)
