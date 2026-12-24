import unittest

from backend.services.availability import consultar_disponibilidad


class AvailabilityTests(unittest.TestCase):
    def test_devuelve_brechas_reales_entre_actividades_con_hora(self) -> None:
        tareas = [
            {
                "nombre": "Clase",
                "estado": "Pendiente",
                "fecha_inicio": "2026-11-17T09:00:00",
                "fecha_fin": "2026-11-17T10:00:00",
            },
            {
                "nombre": "Estudiar",
                "estado": "Pendiente",
                "fecha_inicio": "2026-11-17T12:00:00",
                "fecha_fin": "2026-11-17T13:00:00",
            },
        ]

        resultado = consultar_disponibilidad("2026-11-17", 60, tareas)

        self.assertTrue(resultado["disponible"])
        self.assertEqual(len(resultado["brechas"]), 1)
        self.assertEqual(resultado["brechas"][0]["minutos"], 120)
        self.assertEqual(resultado["zona_horaria"], "America/Mexico_City")

    def test_no_inventa_disponibilidad_sin_dos_actividades_con_hora(self) -> None:
        tareas = [
            {
                "nombre": "Clase",
                "estado": "Pendiente",
                "fecha_inicio": "2026-11-17T09:00:00",
                "fecha_fin": "2026-11-17T10:00:00",
            },
            {
                "nombre": "Sin hora",
                "estado": "Pendiente",
                "fecha_inicio": "2026-11-17",
            },
        ]

        resultado = consultar_disponibilidad("2026-11-17", 30, tareas)

        self.assertFalse(resultado["disponible"])
        self.assertTrue(resultado["insuficiente_informacion"])
        self.assertEqual(len(resultado["actividades_ignoradas"]), 1)

    def test_valida_datos(self) -> None:
        with self.assertRaises(ValueError):
            consultar_disponibilidad("17-11-2026", 30, [])
        with self.assertRaises(ValueError):
            consultar_disponibilidad("2026-11-17", 0, [])


if __name__ == "__main__":
    unittest.main()
