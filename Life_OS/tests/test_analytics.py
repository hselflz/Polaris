import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from backend.services.analytics import (
    finance_insights,
    habit_analytics,
    task_analytics,
)
from backend.storage import habits as habit_store
from backend.storage import tasks as task_store
from backend.storage.database import initialize


class AnalyticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name) / "lifeos.db"
        self.anterior = os.environ.get("LIFEOS_DB_PATH")
        os.environ["LIFEOS_DB_PATH"] = str(self.ruta)
        initialize()
        self.hoy = date(2026, 11, 17)

    def tearDown(self) -> None:
        if self.anterior is None:
            os.environ.pop("LIFEOS_DB_PATH", None)
        else:
            os.environ["LIFEOS_DB_PATH"] = self.anterior
        self.temporal.cleanup()

    def test_resumen_de_tareas_separa_fechas(self) -> None:
        tareas = [
            {
                "id": "t1",
                "nombre": "Terminada",
                "estado": "Completado",
                "fecha_inicio": "2026-11-16T10:00:00",
            },
            {
                "id": "t2",
                "nombre": "Vencida",
                "estado": "Pendiente",
                "fecha_inicio": "2026-11-15T10:00:00",
            },
        ]
        task_store.observe(tareas)
        tareas[0]["estado"] = "Completado"
        task_store.observe(tareas)

        resumen = task_analytics(tareas, 7, lambda: self.hoy)

        self.assertEqual(resumen["programadas"], 2)
        self.assertEqual(resumen["completadas"], 1)
        self.assertEqual(resumen["pendientes"], 1)
        self.assertEqual(resumen["vencidas"], 1)
        self.assertEqual(resumen["porcentaje"], 50)
        self.assertEqual(resumen["periodo"]["inicio"], "2026-11-11")
        self.assertEqual(len(resumen["por_dia"]), 7)

    def test_resumen_indica_historial_insuficiente(self) -> None:
        resumen = task_analytics([], 7, lambda: self.hoy)

        self.assertFalse(resumen["historial_suficiente"])
        self.assertTrue(resumen["notas"])

    def test_resumen_de_habitos_incluye_heatmap_y_consistencia(self) -> None:
        habito = habit_store.create_habit("Leer")
        for dia in ("2026-11-15", "2026-11-16", "2026-11-17"):
            habit_store.set_completion(habito["id"], dia, True)

        resumen = habit_analytics(7, lambda: self.hoy)

        self.assertEqual(resumen["consistencia"], 43)
        self.assertEqual(len(resumen["serie"]), 7)
        self.assertEqual(resumen["habitos"][0]["racha_actual"], 3)
        self.assertEqual(resumen["habitos"][0]["heatmap"][-1]["nivel"], 1)

    def test_insights_financieros_identifican_dia_categoria_y_monto(self) -> None:
        movimientos = [
            {
                "id": "g1",
                "tipo": "gasto",
                "monto_centavos": 10000,
                "categoria": "Comida",
                "concepto": "Cafe",
                "fecha": "2026-11-15",
                "sync_state": "sincronizado",
            },
            {
                "id": "g2",
                "tipo": "gasto",
                "monto_centavos": 20000,
                "categoria": "Transporte",
                "concepto": "Uber",
                "fecha": "2026-11-15",
                "sync_state": "sincronizado",
            },
            {
                "id": "g3",
                "tipo": "gasto",
                "monto_centavos": 50000,
                "categoria": "Hogar",
                "concepto": "Renta",
                "fecha": "2026-11-16",
                "sync_state": "pendiente",
            },
            {
                "id": "i1",
                "tipo": "ingreso",
                "monto_centavos": 100000,
                "categoria": "Sueldo",
                "concepto": "Nomina",
                "fecha": "2026-11-17",
                "sync_state": "sincronizado",
            },
        ]

        resultado = finance_insights(movimientos, 7, fin=self.hoy)
        solo_comida = finance_insights(
            movimientos,
            7,
            fin=self.hoy,
            categoria="comida",
        )

        self.assertEqual(resultado["gastos"]["dia_mayor"]["fecha"], "2026-11-16")
        self.assertEqual(resultado["gastos"]["dia_mayor"]["monto"], 500.0)
        self.assertEqual(
            resultado["gastos"]["categoria_mayor"]["categoria"],
            "Hogar",
        )
        self.assertEqual(
            resultado["gastos"]["movimiento_mayor"]["concepto"],
            "Renta",
        )
        self.assertEqual(resultado["resumen"]["gastos"], 800.0)
        self.assertEqual(resultado["resumen"]["ingresos"], 1000.0)
        self.assertIn("pendiente", resultado["notas"][0])
        self.assertEqual(solo_comida["resumen"]["gastos"], 100.0)


if __name__ == "__main__":
    unittest.main()
