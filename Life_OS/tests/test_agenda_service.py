import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from backend.services.agenda import AgendaService
from backend.storage.database import initialize


class FakeRepository:
    def __init__(self, tareas: list[dict]) -> None:
        self.tareas = tareas
        self.fabricas = 0
        self.creada: dict | None = None
        self.modificada: dict | None = None

    def fabrica(self) -> "FakeRepository":
        self.fabricas += 1
        return self

    def obtener_tareas_semana(self) -> list[dict]:
        return self.tareas

    def crear_tarea(self, **datos) -> str:
        self.creada = datos
        return "Tarea creada correctamente."

    def obtener_tarea_por_id(self, task_id: str) -> dict:
        return next(tarea for tarea in self.tareas if tarea.get("id") == task_id)

    def modificar_tarea_por_id(self, task_id: str, **cambios) -> str:
        self.modificada = {"id": task_id, **cambios}
        return "Tarea modificada correctamente."

    def obtener_tareas_todas(self) -> list[dict]:
        return self.tareas


def crear_servicio(repositorio: FakeRepository) -> AgendaService:
    return AgendaService(
        repositorio.fabrica,
        today_factory=lambda: date(2026, 11, 16),
    )


class AgendaServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name) / "lifeos.db"
        self.anterior = os.environ.get("LIFEOS_DB_PATH")
        os.environ["LIFEOS_DB_PATH"] = str(self.ruta)
        initialize()

        self.repositorio = FakeRepository(
            [
                {
                    "id": "1",
                    "nombre": "Examen",
                    "fecha_inicio": "2026-11-18T08:00:00-06:00",
                    "fecha_fin": "2026-11-18T10:00:00-06:00",
                },
                {
                    "id": "2",
                    "nombre": "Gym",
                    "fecha_inicio": "2026-11-16T10:00:00-06:00",
                    "fecha_fin": "2026-11-16T11:00:00-06:00",
                },
                {
                    "id": "3",
                    "nombre": "Viaje",
                    "fecha_inicio": "2026-11-15T00:00:00-06:00",
                    "fecha_fin": "2026-11-17T00:00:00-06:00",
                },
                {
                    "id": "4",
                    "nombre": "Lejana",
                    "fecha_inicio": "2026-11-24T09:00:00-06:00",
                },
                {
                    "id": "5",
                    "nombre": "Fecha inválida",
                    "fecha_inicio": "no-es-una-fecha",
                },
            ]
        )
        self.servicio = crear_servicio(self.repositorio)

    def test_hoy_incluye_tareas_que_abarcan_hoy(self) -> None:
        tareas = self.servicio.list_today()

        self.assertEqual([tarea["id"] for tarea in tareas], ["3", "2"])

    def test_semana_cubre_siete_dias_desde_hoy(self) -> None:
        tareas = self.servicio.list_week()

        self.assertEqual([tarea["id"] for tarea in tareas], ["2", "1"])

    def test_reutiliza_el_repositorio(self) -> None:
        self.servicio.list_today()
        self.servicio.list_week()

        self.assertEqual(self.repositorio.fabricas, 1)

    def test_crear_tarea_delega_en_el_repositorio(self) -> None:
        resultado = self.servicio.create_task(
            nombre="Leer",
            fecha_inicio="2026-11-17T09:00",
            tipo="Tarea",
        )

        self.assertEqual(resultado, "Tarea creada correctamente.")
        self.assertEqual(
            self.repositorio.creada,
            {
                "nombre": "Leer",
                "fecha_inicio": "2026-11-17T09:00",
                "tipo": "Tarea",
            },
        )

    def test_completar_tarea_usa_id_y_registra_historial(self) -> None:
        mensaje, tarea = self.servicio.complete_task("2")

        self.assertIn("modificada", mensaje)
        self.assertEqual(tarea["estado"], "Completado")
        self.assertEqual(self.repositorio.modificada["estado"], "Completado")

    def test_mover_tarea_conserva_la_hora(self) -> None:
        _, tarea = self.servicio.move_task("2", "2026-11-19")

        self.assertEqual(tarea["fecha_inicio"], "2026-11-19T10:00:00-06:00")
        self.assertEqual(
            self.repositorio.modificada["fecha_inicio"],
            "2026-11-19T10:00:00-06:00",
        )

    def test_resumen_semanal(self) -> None:
        resumen = self.servicio.weekly_summary()

        self.assertEqual(resumen["programadas"], 2)
        self.assertEqual(resumen["inicio"], "2026-11-16")
        self.assertEqual(resumen["fin"], "2026-11-22")

    def tearDown(self) -> None:
        if self.anterior is None:
            os.environ.pop("LIFEOS_DB_PATH", None)
        else:
            os.environ["LIFEOS_DB_PATH"] = self.anterior
        self.temporal.cleanup()


if __name__ == "__main__":
    unittest.main()
