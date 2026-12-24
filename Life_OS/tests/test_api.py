import os
import unittest
from datetime import date
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.providers.base import Message, ProviderConfig
from backend.services.agent import AgentService
from backend.services.finance import parsear_monto


class FakeSession:
    def __init__(self, config: ProviderConfig, provider=None) -> None:
        self.provider_config = config
        self.messages = [
            Message(role="system", content="prompt"),
            Message(role="user", content="hola"),
            Message(role="assistant", content="buenas"),
        ]

    def send(self, message: str) -> str:
        return "ok"

    def switch_model(self, config: ProviderConfig, provider=None) -> None:
        self.provider_config = config

    def reset(self) -> None:
        self.messages = [Message(role="system", content="prompt")]


def crear_servicio() -> AgentService:
    return AgentService(
        lambda: object(),
        session_factory=lambda config, agenda, provider=None: FakeSession(
            config,
            provider,
        ),
        persist=False,
    )


class FakeAgendaService:
    def __init__(self) -> None:
        self.creada: dict | None = None
        self.movida: str | None = None

    def list_today(self) -> list[dict]:
        return [
            {
                "id": "tarea-1",
                "nombre": "Gym",
                "fecha_inicio": "2026-11-16T10:00:00-06:00",
                "fecha_fin": "2026-11-16T11:00:00-06:00",
                "estado": "Pendiente",
                "tipo": "Tarea",
                "area": "Personal",
                "descripcion": "",
            }
        ]

    def list_week(self) -> list[dict]:
        return self.list_today()

    def create_task(self, **datos) -> str:
        self.creada = datos
        return "Tarea creada correctamente."

    def list_all(self) -> list[dict]:
        return self.list_today()

    def complete_task(self, task_id: str) -> tuple[str, dict]:
        tarea = self.list_today()[0]
        return "Tarea completada.", {**tarea, "estado": "Completado"}

    def move_task(self, task_id: str, fecha: str) -> tuple[str, dict]:
        self.movida = fecha
        tarea = self.list_today()[0]
        return "Tarea movida.", {**tarea, "fecha_inicio": fecha}

    def weekly_summary(self) -> dict:
        return {
            "inicio": "2026-11-16",
            "fin": "2026-11-22",
            "programadas": 1,
            "completadas": 0,
            "pendientes": 1,
            "vencidas": 0,
            "porcentaje": 0,
            "por_dia": [],
            "notas": [],
            "historial_suficiente": False,
        }


class FakeAnalyticsService:
    def task_summary(self, dias: int = 7) -> dict:
        return {"periodo": {"dias": dias}, "programadas": 1, "notas": []}

    def habit_summary(self, dias: int = 30) -> dict:
        return {"periodo": {"dias": dias}, "habitos": [], "notas": []}

    def finance_summary(self, dias: int = 30) -> dict:
        return {"periodo": {"dias": dias}, "ingresos": 1000, "notas": []}

    def dashboard_summary(self, dias: int = 30) -> dict:
        return {"periodo": {"dias": dias}, "finanzas": self.finance_summary(dias)}


class FakeFinanceService:
    def __init__(self) -> None:
        self.movimientos: list[dict] = []
        self.reenvios = 0

    def listar(self, **filtros) -> list[dict]:
        return self.movimientos

    def obtener(self, transaction_id: str) -> dict | None:
        return next(
            (item for item in self.movimientos if item["id"] == transaction_id),
            None,
        )

    def registrar(self, **datos) -> dict:
        movimiento = {
            "id": "fin-1",
            "monto_centavos": parsear_monto(datos["monto"]),
            "concepto": datos["concepto"],
            "tipo": datos["tipo"],
            "categoria": datos.get("categoria") or "Otros",
            "fecha": datos.get("fecha") or "2026-11-17",
            "sync_state": "sincronizado",
        }
        self.movimientos.append(movimiento)
        return {"movimiento": movimiento, "sync": "sincronizado con Notion"}

    def corregir(self, transaction_id: str, cambios: dict) -> dict:
        for movimiento in self.movimientos:
            if movimiento["id"] == transaction_id:
                if "monto" in cambios:
                    movimiento["monto_centavos"] = parsear_monto(cambios.pop("monto"))
                if "fecha" in cambios:
                    movimiento["fecha"] = date.fromisoformat(
                        cambios["fecha"]
                    ).isoformat()
                movimiento.update(cambios)
                return {"movimiento": movimiento, "sync": "sincronizado con Notion"}
        raise LookupError("No se encontró el movimiento.")

    def eliminar(self, transaction_id: str) -> dict:
        movimiento = next(
            (item for item in self.movimientos if item["id"] == transaction_id),
            None,
        )
        if movimiento is None:
            raise LookupError("No se encontró el movimiento.")
        self.movimientos.remove(movimiento)
        return {"movimiento": movimiento, "sync": "sincronizado con Notion"}

    def analizar_importacion(self, texto: str, nombre_archivo: str = "") -> dict:
        return {
            "metadata": {
                "nombre_archivo": nombre_archivo,
                "registros_encontrados": 1,
                "advertencias": [],
            },
            "movimientos": [
                {
                    "indice": 1,
                    "fecha": "2026-11-19",
                    "tipo": "gasto",
                    "monto_centavos": 11100,
                    "concepto": "Café",
                    "categoria": "Comida",
                    "estado": "nuevo",
                    "seleccionado": True,
                }
            ],
            "errores": [],
            "resumen": {"nuevos": 1, "duplicados": 0, "posibles": 0, "errores": 0},
        }

    def importar_filas(self, filas: list[dict]) -> dict:
        creados = []
        for fila in filas:
            creado = self.registrar(
                tipo=fila["tipo"],
                monto=fila["monto_centavos"],
                concepto=fila["concepto"],
                fecha=fila["fecha"],
                categoria=fila.get("categoria", ""),
            )
            creados.append({"indice": fila.get("indice"), **creado})
        return {"creados": creados, "omitidos": [], "errores": []}

    def reenviar_pendientes(self) -> list[dict]:
        self.reenvios += 1
        return []


class FakeHabitService:
    def list_habits(self) -> list[dict]:
        return [
            {
                "id": "h1",
                "nombre": "Leer",
                "descripcion": "",
                "frecuencia": "diaria",
                "fecha_creacion": "2026-11-16T10:00:00",
                "archivado": False,
                "estadisticas": {"completados": 1},
            }
        ]

    def create_habit(self, **datos) -> dict:
        return {"id": "h2", **datos}

    def delete_habit(self, habit_id: str) -> bool:
        return True

    def set_completion(self, habit_id: str, fecha: str, completado: bool) -> dict:
        return {"habit_id": habit_id, "fecha": fecha, "completado": completado}


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self._db_env = patch.dict(
            os.environ,
            {"LIFEOS_DB_PATH": os.path.join(self._temporary.name, "test.db")},
        )
        self._db_env.start()
        self.addCleanup(self._db_env.stop)

        self._state_keys = (
            "agent_service",
            "agenda_service",
            "analytics_service",
            "finance_service",
            "habit_service",
        )
        self._previous_state = {
            key: getattr(app.state, key)
            for key in self._state_keys
            if hasattr(app.state, key)
        }

        self.client = TestClient(app)
        self.client.__enter__()
        app.state.agent_service = crear_servicio()
        app.state.agenda_service = FakeAgendaService()
        app.state.analytics_service = FakeAnalyticsService()
        app.state.finance_service = FakeFinanceService()
        app.state.habit_service = FakeHabitService()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        for key in self._state_keys:
            if key in self._previous_state:
                setattr(app.state, key, self._previous_state[key])
            elif hasattr(app.state, key):
                delattr(app.state, key)

    def test_health(self) -> None:
        response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_modelos(self) -> None:
        response = self.client.get("/api/v1/models")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    def test_agenda_hoy_y_semana(self) -> None:
        today_response = self.client.get("/api/v1/agenda/today")
        week_response = self.client.get("/api/v1/agenda/week")

        self.assertEqual(today_response.status_code, 200)
        self.assertEqual(week_response.status_code, 200)
        self.assertEqual(today_response.json()[0]["nombre"], "Gym")
        self.assertEqual(week_response.json()[0]["id"], "tarea-1")

    def test_crear_tarea(self) -> None:
        response = self.client.post(
            "/api/v1/agenda/tasks",
            json={
                "nombre": "Leer",
                "fecha_inicio": "2026-11-17T09:00",
                "tipo": "Tarea",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"message": "Tarea creada correctamente."},
        )
        self.assertEqual(
            app.state.agenda_service.creada["nombre"],
            "Leer",
        )
        self.assertEqual(
            app.state.agenda_service.creada["area"],
            "",
        )

    def test_crear_tarea_sin_nombre(self) -> None:
        response = self.client.post(
            "/api/v1/agenda/tasks",
            json={"nombre": "   "},
        )

        self.assertEqual(response.status_code, 422)

    def test_completar_y_mover_tarea(self) -> None:
        completa = self.client.post("/api/v1/agenda/tasks/tarea-1/complete")
        movida = self.client.post(
            "/api/v1/agenda/tasks/tarea-1/move",
            json={"fecha": "2026-11-20"},
        )

        self.assertEqual(completa.status_code, 200)
        self.assertEqual(completa.json()["task"]["estado"], "Completado")
        self.assertEqual(movida.status_code, 200)
        self.assertEqual(app.state.agenda_service.movida, "2026-11-20")

    def test_todas_las_tareas_y_resumen(self) -> None:
        todas = self.client.get("/api/v1/agenda/all")
        resumen = self.client.get("/api/v1/agenda/summary")

        self.assertEqual(todas.status_code, 200)
        self.assertEqual(resumen.status_code, 200)
        self.assertEqual(resumen.json()["programadas"], 1)

    def test_habitos_y_analitica(self) -> None:
        habitos = self.client.get("/api/v1/habits")
        creado = self.client.post(
            "/api/v1/habits",
            json={"nombre": "Correr", "descripcion": "", "frecuencia": "diaria"},
        )
        completado = self.client.post(
            "/api/v1/habits/h1/completion",
            json={"fecha": "2026-11-17", "completado": True},
        )
        tareas_analytics = self.client.get("/api/v1/analytics/tasks?dias=30")
        habitos_analytics = self.client.get("/api/v1/analytics/habits?dias=7")

        self.assertEqual(habitos.status_code, 200)
        self.assertEqual(habitos.json()[0]["nombre"], "Leer")
        self.assertEqual(creado.status_code, 201)
        self.assertEqual(completado.json()["completado"], True)
        self.assertEqual(tareas_analytics.json()["periodo"]["dias"], 30)
        self.assertEqual(habitos_analytics.json()["periodo"]["dias"], 7)

    def test_finanzas_y_dashboard(self) -> None:
        creado = self.client.post(
            "/api/v1/finance/transactions",
            json={
                "tipo": "gasto",
                "monto": "250",
                "concepto": "Café",
                "fecha": "2026-11-17",
            },
        )
        lista = self.client.get("/api/v1/finance/transactions")
        detalle = self.client.get("/api/v1/finance/transactions/fin-1")
        resumen = self.client.get("/api/v1/analytics/finance?dias=30")
        dashboard = self.client.get("/api/v1/dashboard/summary?dias=30")

        self.assertEqual(creado.status_code, 201)
        self.assertEqual(creado.json()["movimiento"]["monto_centavos"], 25000)
        self.assertEqual(lista.status_code, 200)
        self.assertEqual(lista.json()[0]["concepto"], "Café")
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.json()["concepto"], "Café")
        self.assertEqual(resumen.json()["periodo"]["dias"], 30)
        self.assertEqual(dashboard.json()["finanzas"]["ingresos"], 1000)

    def test_corregir_eliminar_y_reintentar_finanzas(self) -> None:
        self.client.post(
            "/api/v1/finance/transactions",
            json={"tipo": "gasto", "monto": "100", "concepto": "Taxi"},
        )
        corregido = self.client.patch(
            "/api/v1/finance/transactions/fin-1",
            json={"monto": "150"},
        )
        reintentos = self.client.post("/api/v1/finance/sync/retry")
        eliminado = self.client.delete("/api/v1/finance/transactions/fin-1")

        self.assertEqual(corregido.status_code, 200)
        self.assertEqual(corregido.json()["movimiento"]["monto_centavos"], 15000)
        self.assertEqual(reintentos.json(), [])
        self.assertEqual(app.state.finance_service.reenvios, 1)
        self.assertEqual(eliminado.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/finance/transactions").json(), [])

    def test_finanzas_rechaza_monto_invalido(self) -> None:
        respuesta = self.client.post(
            "/api/v1/finance/transactions",
            json={"tipo": "gasto", "monto": "abc", "concepto": "Café"},
        )

        self.assertEqual(respuesta.status_code, 422)

    def test_finanzas_valida_filtros_y_detalle_inexistente(self) -> None:
        tipo = self.client.get("/api/v1/finance/transactions?tipo=otro")
        fecha = self.client.get("/api/v1/finance/transactions?fecha_desde=mala")
        rango = self.client.get(
            "/api/v1/finance/transactions?fecha_desde=2026-11-20&fecha_hasta=2026-11-17"
        )
        detalle = self.client.get("/api/v1/finance/transactions/no-existe")

        self.assertEqual(tipo.status_code, 422)
        self.assertEqual(fecha.status_code, 422)
        self.assertEqual(rango.status_code, 422)
        self.assertEqual(detalle.status_code, 404)

    def test_importacion_de_csv_analiza_y_confirma(self) -> None:
        analisis = self.client.post(
            "/api/v1/finance/imports/analyze",
            json={"texto": "FECHA,...", "nombre_archivo": "mov.csv"},
        )
        self.assertEqual(analisis.status_code, 200)
        fila = analisis.json()["movimientos"][0]

        importacion = self.client.post(
            "/api/v1/finance/imports",
            json={"filas": [fila]},
        )

        self.assertEqual(importacion.status_code, 200)
        self.assertEqual(len(importacion.json()["creados"]), 1)
        self.assertEqual(
            self.client.get("/api/v1/finance/transactions").json()[0]["concepto"],
            "Café",
        )

    def test_ciclo_de_vida_de_la_sesion(self) -> None:
        response = self.client.post(
            "/api/v1/sessions",
            json={"provider": "ollama", "model": "qwen3.5:4b"},
        )
        self.assertEqual(response.status_code, 201)
        session_id = response.json()["id"]

        listado = self.client.get("/api/v1/sessions")
        self.assertEqual(listado.status_code, 200)
        self.assertEqual(listado.json()[0]["id"], session_id)

        response = self.client.get(f"/api/v1/sessions/{session_id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["messages"][0]["content"], "hola")

        response = self.client.post(
            f"/api/v1/sessions/{session_id}/messages",
            json={"message": "hola"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"role": "assistant", "content": "ok"},
        )

        response = self.client.post(
            f"/api/v1/sessions/{session_id}/model",
            json={"provider": "ollama", "model": "qwen3.5:2b"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "ollama")

        response = self.client.post(f"/api/v1/sessions/{session_id}/reset")
        self.assertEqual(response.status_code, 204)

        response = self.client.delete(f"/api/v1/sessions/{session_id}")
        self.assertEqual(response.status_code, 204)

        response = self.client.get(f"/api/v1/sessions/{session_id}")
        self.assertEqual(response.status_code, 404)

    def test_sesion_inexistente(self) -> None:
        response = self.client.get("/api/v1/sessions/no-existe")

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
