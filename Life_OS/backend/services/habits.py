from datetime import date

from backend.storage import habits as habit_store


class HabitService:
    """Operaciones de hábitos sobre el almacenamiento local."""

    def list_habits(self) -> list[dict]:
        resultado = []
        for habito in habit_store.list_habits():
            stats = habit_store.stats(habito["id"])
            resultado.append({**habito, "estadisticas": stats})
        return resultado

    def create_habit(self, **datos) -> dict:
        return habit_store.create_habit(**datos)

    def update_habit(self, habit_id: str, **datos) -> dict | None:
        return habit_store.update_habit(habit_id, **datos)

    def set_archived(self, habit_id: str, archivado: bool) -> dict | None:
        return habit_store.set_archived(habit_id, archivado)

    def delete_habit(self, habit_id: str) -> bool:
        return habit_store.delete_habit(habit_id)

    def set_completion(
        self,
        habit_id: str,
        fecha: date | str,
        completado: bool,
    ) -> dict:
        return habit_store.set_completion(habit_id, fecha, completado)
