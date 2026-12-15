import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.services.finance import FinanceService
from backend.services.importador_financiero import (
    analizar_csv,
    clave_texto,
    extraer_contraparte,
)

CSV_SANTANDER = (
    "Detalle del 01/nov/2026 al 20/nov/2026 de la cuenta **2195,"
    "Número de registros: 3\n"
    "FECHA,HORA,SUCURSAL,CONCEPTO,RETIRO,DEPOSITO,SALDO,REFERENCIA\n"
    "19/Nov/2026,18:13:25,0784,MERCADOPAGO *BA  Xochimilco      93,"
    "$ -111,-,$ 1230.71,000032582\n"
    "17/Nov/2026,23:41:26,3597,TRANSFERENCIA A FERNANDA CHAVEZ,"
    "$ -150,-,$ 2031.93,6997451\n"
    "17/Nov/2026,23:18:42,7465,Transferencia interbancaria,"
    "-,$ 151.24,$ 2181.93,171126\n"
)

CSV_PROBABLE = (
    "Detalle del 01/nov/2026 al 20/nov/2026 de la cuenta **2195,"
    "Número de registros: 1\n"
    "FECHA,HORA,SUCURSAL,CONCEPTO,RETIRO,DEPOSITO,SALDO,REFERENCIA\n"
    "18/Nov/2026,10:00:00,3597,TRANSFERENCIA A FERNANDA CHAVEZ,"
    "$ -150,-,$ 1500.00,9999999\n"
)

CSV_REPETIDO = (
    "Detalle del 01/nov/2026 al 20/nov/2026 de la cuenta **2195,"
    "Número de registros: 2\n"
    "FECHA,HORA,SUCURSAL,CONCEPTO,RETIRO,DEPOSITO,SALDO,REFERENCIA\n"
    "19/Nov/2026,18:13:25,0784,MERCADOPAGO *BA  Xochimilco      93,"
    "$ -111,-,$ 1230.71,000032582\n"
    "19/Nov/2026,18:13:26,0784,MERCADOPAGO *BA  Xochimilco      93,"
    "$ -111,-,$ 1119.71,000032582\n"
)


class FakeSyncer:
    def sincronizar(self, movimiento: dict) -> str | None:
        return "notion-test"


class ParserSantanderTests(unittest.TestCase):
    def test_parsea_metadata_y_movimientos(self) -> None:
        resultado = analizar_csv(CSV_SANTANDER, "movimientos.csv")

        self.assertEqual(resultado["metadata"]["cuenta"], "**2195")
        self.assertEqual(resultado["metadata"]["periodo_desde"], "2026-11-01")
        self.assertEqual(resultado["metadata"]["registros_esperados"], 3)
        self.assertEqual(resultado["metadata"]["registros_encontrados"], 3)
        self.assertEqual(resultado["errores"], [])

        primero = resultado["movimientos"][0]
        self.assertEqual(primero["fecha"], "2026-11-19")
        self.assertEqual(primero["tipo"], "gasto")
        self.assertEqual(primero["monto_centavos"], 11100)
        self.assertEqual(primero["concepto"], "Mercadopago *BA Xochimilco 93")
        self.assertEqual(primero["categoria"], "Comida")
        self.assertEqual(primero["referencia"], "000032582")
        self.assertTrue(primero["fingerprint"])

        segundo = resultado["movimientos"][1]
        self.assertEqual(segundo["concepto"], "Transferencia a Fernanda Chavez")
        self.assertEqual(segundo["monto_centavos"], 15000)
        self.assertEqual(segundo["categoria"], "Otros")

        tercero = resultado["movimientos"][2]
        self.assertEqual(tercero["tipo"], "ingreso")
        self.assertEqual(tercero["monto_centavos"], 15124)

    def test_extrae_contraparte_y_clave(self) -> None:
        self.assertEqual(
            extraer_contraparte("TRANSFERENCIA A ANGEL DE LOS SANTOS"),
            "ANGEL DE LOS SANTOS",
        )
        self.assertIsNone(extraer_contraparte("Transferencia interbancaria"))
        self.assertEqual(clave_texto("Café Águila"), "cafe aguila")

    def test_rechaza_cabecera_desconocida(self) -> None:
        with self.assertRaises(ValueError):
            analizar_csv("FECHA,MONTO\n19/Nov/2026,10")


class ImportacionFinancieraTests(unittest.TestCase):
    def setUp(self) -> None:
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        parche = patch.dict(
            os.environ,
            {"LIFEOS_DB_PATH": str(Path(temporal.name) / "lifeos.db")},
        )
        parche.start()
        self.addCleanup(parche.stop)
        self.servicio = FinanceService(syncer=FakeSyncer())

    def test_analiza_y_detecta_duplicados_exactos(self) -> None:
        primero = self.servicio.analizar_importacion(CSV_SANTANDER)
        self.assertEqual(primero["resumen"]["nuevos"], 3)

        importado = self.servicio.importar_filas(primero["movimientos"])
        self.assertEqual(len(importado["creados"]), 3)
        self.assertEqual(importado["omitidos"], [])
        self.assertEqual(importado["errores"], [])

        segundo = self.servicio.analizar_importacion(CSV_SANTANDER)
        self.assertEqual(segundo["resumen"]["duplicados"], 3)
        self.assertTrue(
            all(
                not fila["seleccionado"] and fila["estado"] == "duplicado"
                for fila in segundo["movimientos"]
            )
        )

    def test_detecta_duplicado_probable_por_persona_y_monto(self) -> None:
        primero = self.servicio.analizar_importacion(CSV_SANTANDER)
        self.servicio.importar_filas(primero["movimientos"])

        resultado = self.servicio.analizar_importacion(CSV_PROBABLE)
        fila = resultado["movimientos"][0]

        self.assertEqual(fila["estado"], "posible_duplicado")
        self.assertTrue(fila["seleccionado"])
        self.assertIn("Fernanda Chavez", fila["motivo"])
        self.assertEqual(resultado["resumen"]["posibles"], 1)

    def test_detecta_duplicado_interno_en_csv(self) -> None:
        resultado = self.servicio.analizar_importacion(CSV_REPETIDO)

        self.assertEqual(resultado["movimientos"][0]["estado"], "nuevo")
        self.assertEqual(resultado["movimientos"][1]["estado"], "duplicado_interno")
        self.assertFalse(resultado["movimientos"][1]["seleccionado"])

    def test_importa_solo_seleccionados_y_guarda_metadatos(self) -> None:
        preview = self.servicio.analizar_importacion(CSV_SANTANDER)
        fila = preview["movimientos"][0]
        fila["categoria"] = "Entretenimiento"

        importado = self.servicio.importar_filas([fila])
        movimiento = importado["creados"][0]["movimiento"]

        self.assertEqual(movimiento["categoria"], "Entretenimiento")
        self.assertEqual(movimiento["referencia"], "000032582")
        self.assertEqual(movimiento["banco"], "Santander")
        self.assertEqual(movimiento["cuenta"], "**2195")
        self.assertEqual(movimiento["origen"], "santander_csv")
        self.assertIsNotNone(movimiento["importado_en"])
        self.assertEqual(movimiento["sync_state"], "sincronizado")


if __name__ == "__main__":
    unittest.main()
