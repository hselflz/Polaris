import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from backend.agent.guards import (
    GuardState,
    formatear_pendientes,
    manejar_solicitud_mover,
    resolver_fecha_usuario,
    tipo_consulta_pendientes,
)
from backend.agent.session import AgentSession
from backend.agent.tools import Toolbox
from backend.notion.repository import NotionAgendaRepository
from backend.providers.base import (
    LLMResponse,
    ProviderConfig,
    ToolCall,
    ToolSpec,
)
from cli.main import elegir_modelo

ZONA_HORARIA = ZoneInfo("America/Mexico_City")
NOMBRES_DIAS = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)


class FakeProvider:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self.responses = list(responses)
        self.llamadas = 0
        self.config = ProviderConfig("fake", "fake-model")

    def validate(self) -> None:
        pass

    def complete(self, messages, tools) -> LLMResponse:
        respuesta = self.responses[self.llamadas]
        self.llamadas += 1
        return respuesta


def crear_sesion(provider: FakeProvider, **kwargs) -> AgentSession:
    return AgentSession(
        ProviderConfig("fake", "fake-model"),
        NotionAgendaRepository("database-de-prueba"),
        provider=provider,
        **kwargs,
    )


class FakeAgenda:
    label = "Agenda de prueba"

    def __init__(self, tareas: list[dict]) -> None:
        self.tareas = tareas
        self.consultas_sin_fecha = 0

    def obtener_tareas_semana(self) -> list[dict]:
        return self.tareas

    def obtener_tareas_pendientes(self) -> list[dict]:
        self.consultas_sin_fecha += 1
        return self.tareas


class AgentSessionTests(unittest.TestCase):
    def test_ejecuta_herramienta_y_devuelve_respuesta_final(self) -> None:
        provider = FakeProvider(
            [
                LLMResponse(
                    tool_calls=[
                        ToolCall(
                            id="call-1",
                            name="herramienta_falsa",
                            arguments={"valor": 7},
                        )
                    ]
                ),
                LLMResponse(content="Listo."),
            ]
        )
        session = crear_sesion(provider)
        session.tools = [
            ToolSpec(
                name="herramienta_falsa",
                description="Herramienta de prueba.",
                parameters={"type": "object", "properties": {}},
                func=lambda valor: f"resultado {valor}",
            )
        ]
        session.functions = {tool.name: tool for tool in session.tools}

        respuesta = session.send("hola")

        self.assertEqual(respuesta, "Listo.")
        self.assertEqual(session.messages[1].role, "user")
        self.assertEqual(session.messages[2].role, "assistant")
        self.assertEqual(session.messages[3].role, "tool")
        self.assertIn("resultado 7", session.messages[3].content)
        self.assertEqual(session.messages[-1].content, "Listo.")

    def test_limita_las_rondas_de_herramientas(self) -> None:
        provider = FakeProvider(
            [
                LLMResponse(
                    tool_calls=[
                        ToolCall(
                            id=f"call-{indice}",
                            name="herramienta_falsa",
                            arguments={},
                        )
                    ]
                )
                for indice in range(2)
            ]
        )
        session = crear_sesion(provider, max_tool_rounds=2)
        session.tools = [
            ToolSpec(
                name="herramienta_falsa",
                description="Herramienta de prueba.",
                parameters={"type": "object", "properties": {}},
                func=lambda: "ok",
            )
        ]
        session.functions = {tool.name: tool for tool in session.tools}

        respuesta = session.send("hola")

        self.assertIn("límite de 2 rondas", respuesta)
        self.assertEqual(provider.llamadas, 2)

    def test_cambiar_modelo_conserva_historial(self) -> None:
        provider = FakeProvider([LLMResponse(content="Primera respuesta.")])
        session = crear_sesion(provider)
        session.send("hola")

        historial_antes = list(session.messages)
        nuevo_provider = FakeProvider([LLMResponse(content="Otra.")])
        nuevo_config = ProviderConfig("fake2", "otro-modelo")

        session.switch_model(nuevo_config, provider=nuevo_provider)

        self.assertEqual(session.messages, historial_antes)
        self.assertEqual(session.provider_config, nuevo_config)
        self.assertIs(session.provider, nuevo_provider)

    def test_reset_limpia_historial_y_estado(self) -> None:
        provider = FakeProvider([LLMResponse(content="Respuesta.")])
        session = crear_sesion(provider)
        session.send("hola")
        session.guard_state.pending_move = {"fecha": "2026-01-01"}
        session.toolbox.requested_date = "2026-01-01"

        session.reset()

        self.assertEqual(len(session.messages), 1)
        self.assertEqual(session.messages[0].role, "system")
        self.assertIsNone(session.guard_state.pending_move)
        self.assertIsNone(session.toolbox.requested_date)


class MoveGuardTests(unittest.TestCase):
    def test_mover_ignora_fecha_pendiente_de_otro_turno(self) -> None:
        class FakeAgenda:
            def __init__(self) -> None:
                self.cambios: dict | None = None

            def obtener_tarea_por_nombre(self, nombre_tarea: str) -> dict:
                return {
                    "nombre": nombre_tarea,
                    "fecha_inicio": "2026-11-17T10:00:00-06:00",
                    "fecha_fin": "2026-11-17T11:00:00-06:00",
                }

            def modificar_tarea_por_nombre(self, **cambios) -> str:
                self.cambios = cambios
                return f"Tarea '{cambios['nombre_tarea']}' modificada correctamente."

        agenda = FakeAgenda()
        toolbox = Toolbox(agenda)
        toolbox.requested_date = date(2026, 11, 17)

        respuesta = manejar_solicitud_mover(
            toolbox,
            GuardState(),
            "mueve Gym al viernes",
            date(2026, 11, 16),
        )

        self.assertIsNotNone(respuesta)
        self.assertIn("2026-11-20", respuesta)
        self.assertIsNotNone(agenda.cambios)
        self.assertEqual(
            agenda.cambios["fecha_inicio"],
            "2026-11-20T10:00:00-06:00",
        )


class CrearTareaDetalleTests(unittest.TestCase):
    def test_resuelve_el_lunes_como_proximo_lunes(self) -> None:
        self.assertEqual(
            resolver_fecha_usuario("crear tarea el lunes", date(2026, 11, 25)),
            date(2026, 11, 30),
        )

    def test_respuesta_de_creacion_incluye_dia_y_detalles(self) -> None:
        class FakeAgenda:
            def __init__(self) -> None:
                self.datos: dict = {}

            def crear_tarea(self, **datos) -> str:
                self.datos = datos
                return "Éxito: Tarea 'Estudiar' creada correctamente en Notion."

        agenda = FakeAgenda()
        toolbox = Toolbox(agenda)
        toolbox.requested_date = date(2026, 11, 30)

        respuesta = toolbox.crear_tarea(
            nombre="Estudiar",
            fecha_inicio="",
            estado="Pendiente",
            tipo="Tarea",
            area="Personal",
            descripcion="Calcular integrales",
        )

        self.assertEqual(agenda.datos["fecha_inicio"], "2026-11-30")
        self.assertIn("lunes 30 de noviembre de 2026", respuesta)
        self.assertIn("área: Personal", respuesta)
        self.assertIn("descripción: Calcular integrales", respuesta)


class SelectionTests(unittest.TestCase):
    def test_enter_selecciona_qwen_por_defecto(self) -> None:
        config = elegir_modelo(
            entrada=lambda _: "",
            salida=lambda _: None,
        )

        self.assertEqual(config.provider, "ollama")
        self.assertEqual(config.model, "qwen3.5:4b")

    def test_reintenta_si_la_opcion_no_existe(self) -> None:
        entradas = iter(["99", "2"])

        config = elegir_modelo(
            entrada=lambda _: next(entradas),
            salida=lambda _: None,
        )

        self.assertEqual(config.provider, "ollama")
        self.assertEqual(config.model, "qwen3.5:2b")

    def test_permite_escribir_un_modelo_personalizado(self) -> None:
        entradas = iter(["3", "1", "mi-modelo"])

        config = elegir_modelo(
            entrada=lambda _: next(entradas),
            salida=lambda _: None,
        )

        self.assertEqual(config.provider, "ollama")
        self.assertEqual(config.model, "mi-modelo")


class TodayPendingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.agenda = FakeAgenda(
            [
                {
                    "id": "abarca",
                    "nombre": "Viaje",
                    "estado": "Pendiente",
                    "fecha_inicio": "2026-11-16T08:00:00-06:00",
                    "fecha_fin": "2026-11-17T18:00:00-06:00",
                },
                {
                    "id": "hoy",
                    "nombre": "Gym",
                    "estado": "Pendiente",
                    "fecha_inicio": "2026-11-17T10:00:00-06:00",
                    "fecha_fin": "2026-11-17T11:00:00-06:00",
                },
                {
                    "id": "manana",
                    "nombre": "Examen",
                    "estado": "Pendiente",
                    "fecha_inicio": "2026-11-18T10:00:00-06:00",
                },
                {
                    "id": "completada",
                    "nombre": "Terminada",
                    "estado": "Completado",
                    "fecha_inicio": "2026-11-17T09:00:00-06:00",
                },
                {
                    "id": "sin-fecha",
                    "nombre": "Sin fecha",
                    "estado": "Pendiente",
                },
            ]
        )

    def test_detecta_alcance_hoy(self) -> None:
        self.assertEqual(
            tipo_consulta_pendientes("qué pendientes tengo para hoy"),
            "hoy",
        )
        self.assertEqual(tipo_consulta_pendientes("¿hay pendientes hoy?"), "hoy")
        self.assertEqual(
            tipo_consulta_pendientes("qué pendientes tengo esta semana"),
            "semana",
        )
        self.assertEqual(
            tipo_consulta_pendientes("qué pendientes tengo"),
            "todas",
        )

    def test_filtra_pendientes_que_abarcan_hoy(self) -> None:
        tareas = Toolbox(self.agenda).revisar_pendientes_hoy(date(2026, 11, 17))

        self.assertEqual([tarea["id"] for tarea in tareas], ["abarca", "hoy"])

    def test_formatea_alcance_hoy(self) -> None:
        self.assertEqual(
            formatear_pendientes([], "hoy"),
            "No tienes tareas pendientes para hoy.",
        )
        self.assertTrue(
            formatear_pendientes([{"nombre": "Gym"}], "hoy").startswith(
                "Tareas pendientes para hoy:"
            )
        )

    def test_la_sesion_usa_el_filtro_de_hoy(self) -> None:
        provider = FakeProvider([])
        session = AgentSession(
            ProviderConfig("fake", "fake-model"),
            self.agenda,
            provider=provider,
            today_factory=lambda: date(2026, 11, 17),
        )

        respuesta = session.send("qué pendientes tengo para hoy")

        self.assertIn("Tareas pendientes para hoy:", respuesta)
        self.assertIn("Viaje", respuesta)
        self.assertIn("Gym", respuesta)
        self.assertNotIn("Examen", respuesta)
        self.assertEqual(self.agenda.consultas_sin_fecha, 0)
        self.assertEqual(provider.llamadas, 0)


class PendingFormatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.anio = datetime.now(ZONA_HORARIA).year

    def test_muestra_dia_y_rango_de_horas(self) -> None:
        texto = formatear_pendientes(
            [
                {
                    "nombre": "Gym",
                    "fecha_inicio": f"{self.anio}-05-01T10:00:00-06:00",
                    "fecha_fin": f"{self.anio}-05-01T12:00:00-06:00",
                }
            ],
            "semana",
        )

        dia = NOMBRES_DIAS[date(self.anio, 5, 1).weekday()]
        self.assertIn(
            f"- Gym — {dia} 1 de mayo a las 10:00 hasta las 12:00",
            texto,
        )

    def test_fecha_sin_hora_no_muestra_horas(self) -> None:
        texto = formatear_pendientes(
            [{"nombre": "Cumpleaños", "fecha_inicio": f"{self.anio}-05-01"}],
            "semana",
        )

        self.assertIn("1 de mayo", texto)
        self.assertNotIn("a las", texto)

    def test_tarea_sin_fecha_muestra_solo_el_nombre(self) -> None:
        texto = formatear_pendientes([{"nombre": "Sin fecha"}], "todas")

        self.assertIn("- Sin fecha", texto)


class AvailabilityToolTests(unittest.TestCase):
    def test_herramienta_no_modifica_tareas_y_reporta_brechas(self) -> None:
        agenda = FakeAgenda(
            [
                {
                    "nombre": "Clase",
                    "estado": "Pendiente",
                    "fecha_inicio": "2026-11-17T09:00:00-06:00",
                    "fecha_fin": "2026-11-17T10:00:00-06:00",
                },
                {
                    "nombre": "Gym",
                    "estado": "Pendiente",
                    "fecha_inicio": "2026-11-17T12:00:00-06:00",
                    "fecha_fin": "2026-11-17T13:00:00-06:00",
                },
            ]
        )
        toolbox = Toolbox(agenda)

        resultado = toolbox.consultar_disponibilidad("2026-11-17", 45)

        self.assertTrue(resultado["disponible"])
        self.assertEqual(len(resultado["brechas"]), 1)
        self.assertEqual(len(agenda.tareas), 2)


if __name__ == "__main__":
    unittest.main()
