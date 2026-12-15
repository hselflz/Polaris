import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from backend.agent.guards import (
    es_intencion_financiera,
    manejar_confirmacion_financiera,
    resolver_fecha_usuario,
)
from backend.agent.tools import Toolbox
from backend.notion import client as notion_client
from backend.notion.finance import NotionFinanceSync
from backend.services.analytics import finance_analytics
from backend.services.finance import FinanceService, categoria_sugerida, parsear_monto
from backend.storage import finance as finance_store
from backend.storage.database import initialize


class ParseoFinancieroTests(unittest.TestCase):
    def test_parsea_distintos_formatos_de_monto(self) -> None:
        self.assertEqual(parsear_monto(250), 25000)
        self.assertEqual(parsear_monto("$1,234.50"), 123450)
        self.assertEqual(parsear_monto("1.234,50 MXN"), 123450)
        self.assertEqual(parsear_monto("1.5k"), 150000)
        self.assertEqual(parsear_monto("1,5k"), 150000)

    def test_rechaza_montos_invalidos(self) -> None:
        with self.assertRaises(ValueError):
            parsear_monto(0)
        with self.assertRaises(ValueError):
            parsear_monto("abc")

    def test_infiere_categoria_evidente(self) -> None:
        self.assertEqual(categoria_sugerida("gasto", "café"), "Comida")
        self.assertEqual(categoria_sugerida("gasto", "uber"), "Transporte")
        self.assertEqual(categoria_sugerida("ingreso", "sueldo"), "Sueldo")
        self.assertEqual(categoria_sugerida("gasto", "misceláneo"), "Otros")


class FinanceStorageTests(unittest.TestCase):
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

    def test_ciclo_de_sync_y_archivado(self) -> None:
        movimiento = finance_store.create_transaction(
            tipo="gasto",
            monto_centavos=25000,
            moneda="MXN",
            categoria="Comida",
            concepto="Café",
            descripcion="",
            fecha="2026-11-17",
        )
        self.assertEqual(movimiento["sync_state"], "pendiente")

        finance_store.mark_synced(movimiento["id"], "page-1")
        actualizado = finance_store.get_transaction(movimiento["id"])
        self.assertEqual(actualizado["sync_state"], "sincronizado")
        self.assertEqual(actualizado["notion_page_id"], "page-1")

        finance_store.update_transaction(movimiento["id"], concepto="Desayuno")
        self.assertEqual(
            finance_store.get_transaction(movimiento["id"])["sync_state"],
            "pendiente",
        )

        finance_store.archive_transaction(movimiento["id"])
        archivado = finance_store.get_transaction(movimiento["id"])
        self.assertTrue(archivado["archivado"])
        self.assertEqual(archivado["sync_state"], "pendiente_eliminacion")
        self.assertEqual(finance_store.list_transactions(), [])
        self.assertEqual(finance_store.pending_sync()[0]["id"], movimiento["id"])

        finance_store.mark_synced(movimiento["id"], None)
        self.assertEqual(finance_store.pending_sync(), [])


class FakeSyncer:
    def __init__(self, fallar: bool = False) -> None:
        self.fallar = fallar
        self.llamadas = 0

    def sincronizar(self, movimiento: dict) -> str:
        self.llamadas += 1
        if self.fallar:
            raise RuntimeError("Notion no responde")
        return f"page-{movimiento['id']}"


class FinanceServiceTests(unittest.TestCase):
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

    def test_registro_local_se_sincroniza_con_notion(self) -> None:
        syncer = FakeSyncer()
        servicio = FinanceService(syncer)

        resultado = servicio.registrar("gasto", "250", "café", fecha="2026-11-17")

        self.assertIn("sincronizado", resultado["sync"])
        self.assertEqual(
            resultado["movimiento"]["sync_state"],
            "sincronizado",
        )
        self.assertEqual(resultado["movimiento"]["categoria"], "Comida")
        self.assertEqual(syncer.llamadas, 1)
        self.assertEqual(
            finance_store.get_transaction(resultado["movimiento"]["id"])["sync_state"],
            "sincronizado",
        )

    def test_fallo_de_notion_deja_movimiento_pendiente_y_luego_reintenta(self) -> None:
        fallido = FakeSyncer(fallar=True)
        servicio = FinanceService(fallido)

        resultado = servicio.registrar("ingreso", "1000", "sueldo")

        self.assertIn("pendiente", resultado["sync"])
        guardado = finance_store.get_transaction(resultado["movimiento"]["id"])
        self.assertEqual(guardado["sync_state"], "pendiente")
        self.assertIn("Notion", guardado["sync_error"])

        correcto = FakeSyncer()
        reintentos = FinanceService(correcto).reenviar_pendientes()

        self.assertEqual(len(reintentos), 1)
        self.assertEqual(correcto.llamadas, 1)
        self.assertEqual(
            finance_store.get_transaction(resultado["movimiento"]["id"])["sync_state"],
            "sincronizado",
        )

    def test_corregir_y_eliminar_actualizan_estado_local(self) -> None:
        servicio = FinanceService(FakeSyncer())
        creado = servicio.registrar("gasto", "100", "taxi", fecha="2026-11-17")
        identificado = creado["movimiento"]["id"]

        corregido = servicio.corregir(identificado, {"monto": "150"})
        eliminado = servicio.eliminar(identificado)

        self.assertEqual(corregido["movimiento"]["monto_centavos"], 15000)
        self.assertEqual(
            corregido["movimiento"]["sync_state"],
            "sincronizado",
        )
        self.assertTrue(eliminado["movimiento"]["archivado"])
        self.assertEqual(eliminado["movimiento"]["sync_state"], "sincronizado")
        self.assertEqual(servicio.listar(), [])


class FinanceAnalyticsTests(unittest.TestCase):
    def test_resumen_separa_ingresos_gastos_y_tendencias(self) -> None:
        movimientos = [
            {
                "fecha": "2026-11-17",
                "tipo": "ingreso",
                "monto_centavos": 100000,
                "categoria": "Sueldo",
                "concepto": "Sueldo",
                "sync_state": "sincronizado",
                "archivado": False,
            },
            {
                "fecha": "2026-11-17",
                "tipo": "gasto",
                "monto_centavos": 25000,
                "categoria": "Comida",
                "concepto": "Café",
                "sync_state": "pendiente",
                "archivado": False,
            },
            {
                "fecha": "2026-11-16",
                "tipo": "gasto",
                "monto_centavos": 99000,
                "categoria": "Hogar",
                "concepto": "Renta",
                "sync_state": "sincronizado",
                "archivado": True,
            },
        ]

        resumen = finance_analytics(movimientos, 7, lambda: date(2026, 11, 17))

        self.assertEqual(resumen["ingresos"], 1000)
        self.assertEqual(resumen["gastos"], 250)
        self.assertEqual(resumen["neto"], 750)
        self.assertEqual(resumen["tasa_ahorro"], 75)
        self.assertEqual(resumen["movimientos"], 2)
        self.assertEqual(resumen["pendientes_sync"], 1)
        self.assertEqual(resumen["por_categoria"][0]["categoria"], "Comida")
        self.assertEqual(len(resumen["por_dia"]), 7)


class FakeAgenda:
    label = "Agenda de prueba"


class FakeFinance:
    def __init__(self) -> None:
        self.movimientos: list[dict] = []
        self.eliminados: list[str] = []
        self.correcciones: list[tuple[str, dict]] = []
        self.filtros: list[dict] = []
        self.parametros_resumen: dict = {}
        self.parametros_analisis: dict = {}

    def registrar(self, tipo, monto, concepto, fecha="", categoria="", descripcion=""):
        movimiento = {
            "id": f"fin-{len(self.movimientos) + 1}",
            "tipo": tipo,
            "monto_centavos": parsear_monto(monto),
            "concepto": concepto,
            "fecha": fecha or "2026-11-17",
            "categoria": categoria or categoria_sugerida(tipo, concepto),
            "descripcion": descripcion,
        }
        self.movimientos.append(movimiento)
        return {"movimiento": movimiento, "sync": "sincronizado con Notion"}

    def listar(self, **filtros) -> list[dict]:
        self.filtros.append(filtros)
        resultados = list(self.movimientos)
        if filtros.get("tipo"):
            resultados = [
                item for item in resultados if item["tipo"] == filtros["tipo"]
            ]
        if filtros.get("categoria"):
            resultados = [
                item for item in resultados if item["categoria"] == filtros["categoria"]
            ]
        if filtros.get("fecha_desde"):
            resultados = [
                item for item in resultados if item["fecha"] >= filtros["fecha_desde"]
            ]
        if filtros.get("fecha_hasta"):
            resultados = [
                item for item in resultados if item["fecha"] <= filtros["fecha_hasta"]
            ]
        resultados.sort(key=lambda item: item["fecha"], reverse=True)
        if filtros.get("limite"):
            resultados = resultados[: filtros["limite"]]
        return resultados

    def corregir(self, transaction_id: str, cambios: dict) -> dict:
        self.correcciones.append((transaction_id, cambios))
        return {
            "movimiento": {
                "id": transaction_id,
                "concepto": "cafe",
                "monto_centavos": 30000,
            },
            "sync": "sincronizado con Notion",
        }

    def eliminar(self, transaction_id: str) -> dict:
        self.eliminados.append(transaction_id)
        return {
            "movimiento": {
                "id": transaction_id,
                "concepto": "cafe",
                "monto_centavos": 25000,
            },
            "sync": "sincronizado con Notion",
        }

    def resumen(self, dias: int = 30, **filtros) -> dict:
        self.parametros_resumen = {"dias": dias, **filtros}
        return {"dias": dias}

    def analizar(self, dias: int = 30, **filtros) -> dict:
        self.parametros_analisis = {"dias": dias, **filtros}
        return {"dias": dias, "gastos": {"dia_mayor": None}}


class FinanceAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.finance = FakeFinance()
        self.toolbox = Toolbox(FakeAgenda(), self.finance)

    def test_detecta_intencion_y_fecha_relativa_financiera(self) -> None:
        self.assertTrue(es_intencion_financiera("gasté 250 en café ayer"))
        self.assertEqual(
            resolver_fecha_usuario("gasté 250 ayer", date(2026, 11, 17)),
            date(2026, 11, 16),
        )

    def test_tool_registra_gasto_con_categoria_y_fecha(self) -> None:
        self.toolbox.requested_date = date(2026, 11, 17)

        respuesta = self.toolbox.registrar_gasto("250", "cafe")

        movimiento = respuesta["movimiento"]
        self.assertEqual(movimiento["categoria"], "Comida")
        self.assertEqual(movimiento["fecha"], "2026-11-17")

    def test_specs_financieras_estan_disponibles(self) -> None:
        nombres = {spec.name for spec in self.toolbox.specs()}

        self.assertTrue(
            {
                "registrar_gasto",
                "registrar_ingreso",
                "consultar_movimientos",
                "resumen_financiero",
                "analizar_finanzas",
                "corregir_movimiento",
                "eliminar_movimiento",
            }.issubset(nombres)
        )

    def test_resuelve_ultimo_viernes_como_fecha_pasada(self) -> None:
        self.assertEqual(
            resolver_fecha_usuario("el último viernes", date(2026, 11, 22)),
            date(2026, 11, 20),
        )

    def test_consultar_movimientos_acepta_dias_y_categoria(self) -> None:
        self.toolbox.referencia_hoy = date(2026, 11, 17)

        self.toolbox.consultar_movimientos(
            tipo="gasto",
            categoria="Comida",
            dias=7,
        )

        filtros = self.finance.filtros[-1]
        self.assertEqual(filtros["fecha_desde"], "2026-11-11")
        self.assertEqual(filtros["fecha_hasta"], "2026-11-17")
        self.assertEqual(filtros["tipo"], "gasto")
        self.assertEqual(filtros["categoria"], "Comida")

    def test_consultar_movimientos_resuelve_fecha_y_orden(self) -> None:
        self.toolbox.referencia_hoy = date(2026, 11, 17)
        self.finance.movimientos.extend(
            [
                {
                    "id": "fin-1",
                    "tipo": "gasto",
                    "monto_centavos": 10000,
                    "concepto": "cafe",
                    "categoria": "Comida",
                    "fecha": "2026-11-16",
                },
                {
                    "id": "fin-2",
                    "tipo": "gasto",
                    "monto_centavos": 50000,
                    "concepto": "cena",
                    "categoria": "Comida",
                    "fecha": "2026-11-16",
                },
            ]
        )

        resultados = self.toolbox.consultar_movimientos(
            fecha="ayer",
            orden="monto_desc",
        )

        self.assertEqual([item["id"] for item in resultados], ["fin-2", "fin-1"])
        filtros = self.finance.filtros[-1]
        self.assertEqual(filtros["fecha_desde"], "2026-11-16")
        self.assertEqual(filtros["fecha_hasta"], "2026-11-16")

    def test_consultar_movimientos_acepta_periodo_mes(self) -> None:
        self.toolbox.referencia_hoy = date(2026, 11, 17)

        self.toolbox.consultar_movimientos(periodo="este_mes")

        filtros = self.finance.filtros[-1]
        self.assertEqual(filtros["fecha_desde"], "2026-11-01")
        self.assertEqual(filtros["fecha_hasta"], "2026-11-17")

    def test_resumen_y_analisis_reciben_filtros_y_rango(self) -> None:
        self.toolbox.referencia_hoy = date(2026, 11, 17)

        self.toolbox.resumen_financiero(
            tipo="gasto",
            categoria="Comida",
            periodo="este_mes",
        )
        resumen = self.finance.parametros_resumen
        self.assertEqual(resumen["dias"], 17)
        self.assertEqual(resumen["fecha_desde"], "2026-11-01")
        self.assertEqual(resumen["fecha_hasta"], "2026-11-17")
        self.assertEqual(resumen["fin"], date(2026, 11, 17))

        self.toolbox.analizar_finanzas(fecha="2026-11-16", tipo="gasto")
        analisis = self.finance.parametros_analisis
        self.assertEqual(analisis["dias"], 1)
        self.assertEqual(analisis["fecha_desde"], "2026-11-16")
        self.assertEqual(analisis["fecha_hasta"], "2026-11-16")

    def test_fecha_explicita_del_usuario_limita_el_analisis_a_un_dia(self) -> None:
        self.toolbox.requested_date = date(2026, 11, 20)
        self.toolbox.referencia_hoy = date(2026, 11, 22)

        self.toolbox.analizar_finanzas(tipo="gasto")

        analisis = self.finance.parametros_analisis
        self.assertEqual(analisis["dias"], 1)
        self.assertEqual(analisis["fecha_desde"], "2026-11-20")
        self.assertEqual(analisis["fecha_hasta"], "2026-11-20")

    def test_eliminar_pide_confirmacion_y_la_ejecuta(self) -> None:
        self.finance.movimientos.append(
            {
                "id": "fin-1",
                "tipo": "gasto",
                "monto_centavos": 25000,
                "concepto": "cafe",
                "fecha": "2026-11-17",
            }
        )

        solicitud = self.toolbox.eliminar_movimiento(concepto="cafe")
        self.assertTrue(solicitud["requiere_confirmacion"])
        self.assertIsNotNone(self.toolbox.pending_finance)

        respuesta = manejar_confirmacion_financiera(self.toolbox, "sí")
        self.assertIn("eliminé", respuesta)
        self.assertEqual(self.finance.eliminados, ["fin-1"])
        self.assertIsNone(self.toolbox.pending_finance)

    def test_confirmacion_negada_no_modifica_nada(self) -> None:
        self.finance.movimientos.append(
            {
                "id": "fin-1",
                "tipo": "gasto",
                "monto_centavos": 25000,
                "concepto": "cafe",
                "fecha": "2026-11-17",
            }
        )
        self.toolbox.eliminar_movimiento(concepto="cafe")

        respuesta = manejar_confirmacion_financiera(self.toolbox, "no")

        self.assertIn("Cancelado", respuesta)
        self.assertEqual(self.finance.eliminados, [])
        self.assertIsNone(self.toolbox.pending_finance)

    def test_confirmacion_acepta_frases_compuestas(self) -> None:
        self.finance.movimientos.append(
            {
                "id": "fin-1",
                "tipo": "gasto",
                "monto_centavos": 25000,
                "concepto": "cafe",
                "fecha": "2026-11-17",
            }
        )
        self.toolbox.eliminar_movimiento(concepto="cafe")

        respuesta = manejar_confirmacion_financiera(self.toolbox, "sí, hazlo")

        self.assertIn("eliminé", respuesta)
        self.assertEqual(self.finance.eliminados, ["fin-1"])

    def test_mensaje_no_relacionado_descarta_confirmacion_pendiente(self) -> None:
        self.finance.movimientos.append(
            {
                "id": "fin-1",
                "tipo": "gasto",
                "monto_centavos": 25000,
                "concepto": "cafe",
                "fecha": "2026-11-17",
            }
        )
        self.toolbox.eliminar_movimiento(concepto="cafe")

        respuesta = manejar_confirmacion_financiera(
            self.toolbox,
            "¿cuánto gasté esta semana?",
        )

        self.assertIsNone(respuesta)
        self.assertIsNone(self.toolbox.pending_finance)
        self.assertEqual(self.finance.eliminados, [])


class NotionFinanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.movimiento = {
            "id": "fin-1",
            "tipo": "gasto",
            "monto_centavos": 25000,
            "moneda": "MXN",
            "categoria": "Comida",
            "concepto": "Café",
            "descripcion": "",
            "fecha": "2026-11-17",
        }

    def test_crea_pagina_y_reutiliza_la_base(self) -> None:
        with (
            patch.object(
                notion_client,
                "asegurar_database_finanzas",
                return_value="db-fin",
            ) as asegurar,
            patch.object(
                notion_client,
                "buscar_movimiento_financiero",
                return_value="",
            ),
            patch.object(
                notion_client,
                "crear_movimiento_financiero",
                return_value="page-1",
            ) as crear,
        ):
            syncer = NotionFinanceSync()
            primero = syncer.sincronizar(self.movimiento)
            segundo = syncer.sincronizar(self.movimiento)

        self.assertEqual(primero, "page-1")
        self.assertEqual(segundo, "page-1")
        self.assertEqual(asegurar.call_count, 1)
        self.assertEqual(crear.call_count, 2)

    def test_actualiza_y_archiva_pagina_existente(self) -> None:
        with (
            patch.object(
                notion_client,
                "asegurar_database_finanzas",
                return_value="db-fin",
            ),
            patch.object(
                notion_client,
                "actualizar_movimiento_financiero",
                return_value="page-9",
            ) as actualizar,
            patch.object(notion_client, "archivar_movimiento_financiero") as archivar,
        ):
            syncer = NotionFinanceSync()
            syncer.sincronizar({**self.movimiento, "notion_page_id": "page-9"})
            syncer.sincronizar(
                {
                    **self.movimiento,
                    "notion_page_id": "page-9",
                    "archivado": True,
                }
            )

        actualizar.assert_called_once()
        archivar.assert_called_once_with("page-9")

    def test_asegurar_database_agrega_propiedades_faltantes(self) -> None:
        existente = {"id": "db-fin", "properties": {"Concepto": {"title": {}}}}
        with (
            patch.object(
                notion_client,
                "_buscar_objeto",
                return_value=existente,
            ),
            patch.object(notion_client.requests, "patch") as parchear,
        ):
            database_id = notion_client.asegurar_database_finanzas()

        propiedades = parchear.call_args.kwargs["json"]["properties"]
        self.assertEqual(database_id, "db-fin")
        self.assertIn("Fecha", propiedades)
        self.assertIn("ID local", propiedades)

    def test_crear_database_usa_esquema_completo(self) -> None:
        with (
            patch.object(notion_client, "_buscar_objeto", return_value=None),
            patch.object(
                notion_client,
                "_padre_para_finanzas",
                return_value={"type": "page_id", "page_id": "pagina"},
            ),
            patch.object(notion_client.requests, "post") as publicar,
        ):
            publicar.return_value.json.return_value = {"id": "db-fin"}
            database_id = notion_client.crear_database_finanzas()

        propiedades = publicar.call_args.kwargs["json"]["properties"]
        self.assertEqual(database_id, "db-fin")
        self.assertEqual(
            set(propiedades),
            {
                "Concepto",
                "ID local",
                "Tipo",
                "Monto",
                "Moneda",
                "Categoría",
                "Descripción",
                "Fecha",
            },
        )


if __name__ == "__main__":
    unittest.main()
