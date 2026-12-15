import os
import tempfile
import unittest
from pathlib import Path

from backend.storage import habits as habit_store
from backend.storage import tasks as task_store
from backend.storage.database import initialize


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name) / "lifeos.db"
        self.anterior = os.environ.get("LIFEOS_DB_PATH")
        os.environ["LIFEOS_DB_PATH"] = str(self.ruta)
        initialize()

    def tearDown(self) -> None:
        if self.anterior is None:
            os.environ.pop("LIFEOS_DB_PATH", None)
        else:
            os.environ["LIFEOS_DB_PATH"] = self.anterior
        self.temporal.cleanup()

    def test_observa_cambios_y_registra_finalizacion(self) -> None:
        tareas = [
            {
                "id": "t1",
                "nombre": "Leer",
                "estado": "Pendiente",
                "fecha_inicio": "2026-11-17T10:00:00",
            }
        ]

        task_store.observe(tareas)
        task_store.observe(tareas)
        self.assertEqual(len(task_store.history("t1")), 1)

        tareas[0]["estado"] = "Completado"
        task_store.observe(tareas)

        eventos = task_store.history("t1")
        self.assertEqual(len(eventos), 2)
        self.assertIsNotNone(task_store.completed_at("t1"))
        self.assertEqual(eventos[0]["creado_en"], eventos[1]["creado_en"])

    def test_no_inventa_finalizacion_de_tarea_ya_completada(self) -> None:
        task_store.observe(
            [
                {
                    "id": "t2",
                    "nombre": "Ya terminada",
                    "estado": "Completado",
                }
            ]
        )

        self.assertIsNone(task_store.completed_at("t2"))

    def test_habitos_y_cumplimientos(self) -> None:
        habito = habit_store.create_habit("Leer", "20 min", "diaria")
        habit_store.set_completion(habito["id"], "2026-11-15", True)
        habit_store.set_completion(habito["id"], "2026-11-16", True)

        actualizado = habit_store.update_habit(habito["id"], descripcion="30 min")
        stats = habit_store.stats(habito["id"])

        self.assertEqual(actualizado["descripcion"], "30 min")
        self.assertEqual(stats["completados"], 2)
        self.assertEqual(stats["racha_maxima"], 2)
        self.assertEqual(len(habit_store.list_habits()), 1)

        habit_store.delete_habit(habito["id"])
        self.assertEqual(habit_store.list_habits(), [])


if __name__ == "__main__":
    unittest.main()
