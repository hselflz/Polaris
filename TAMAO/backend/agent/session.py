import json
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.agent.guards import (
    NOMBRES_DIAS,
    NOMBRES_MESES,
    GuardState,
    es_consulta_agenda_semana,
    es_intencion_financiera,
    formatear_agenda_semana,
    formatear_pendientes,
    manejar_confirmacion_financiera,
    manejar_solicitud_mover,
    normalizar_texto,
    resolver_fecha_usuario,
    resolver_rango_semana,
    tipo_consulta_pendientes,
)
from backend.agent.tools import Toolbox
from backend.core.config import (
    MAX_HISTORY_MESSAGES,
    MAX_TOOL_ROUNDS,
    cargar_prompt,
)
from backend.providers import get_provider
from backend.providers.base import (
    LLMProvider,
    Message,
    ProviderConfig,
    ToolCall,
)
from backend.repositories.agenda import AgendaRepository

TIME_ZONE = ZoneInfo("America/Mexico_City")
QUICK_MESSAGE_MAX_CHARS = 240
FULL_AGENT_KEYWORDS = re.compile(
    r"\b(?:agenda|tarea|tareas|evento|eventos|nota|notas|pendiente|pendientes|"
    r"calendario|hábito|hábitos|habito|habitos|finanza|finanzas|gasto|gastos|"
    r"ingreso|ingresos|dinero|pagar|pagué|compré|compra|notion|programa|"
    r"programa|programar|agrega|agregar|anota|anotar|crea|crear|reserva|reservar|"
    r"mueve|mover|cambia|cambiar|modifica|modificar|borra|borrar|"
    r"elimina|eliminar|registra|registrar|consulta|consultar)\b",
    re.IGNORECASE,
)


def construir_instrucciones(hoy: date, agenda: AgendaRepository) -> str:
    inicio_semana = hoy - timedelta(days=hoy.weekday())
    inicio_proxima_semana = inicio_semana + timedelta(days=7)
    dias_semana = "\n".join(
        f"{nombre}: {(hoy + timedelta(days=(indice - hoy.weekday()) % 7)).isoformat()}"
        for indice, nombre in enumerate(NOMBRES_DIAS)
    )
    return (
        cargar_prompt()
        + f"""

# CONFIGURACIÓN ACTUAL

Agenda: {agenda.label}
Finanzas: SQLite local con espejo en Notion (FINANZAS Lite), moneda MXN.
Fecha actual local (America/Mexico_City): {hoy.isoformat()}
Ayer: {(hoy - timedelta(days=1)).isoformat()}
Mañana: {(hoy + timedelta(days=1)).isoformat()}
Pasado mañana: {(hoy + timedelta(days=2)).isoformat()}
Inicio del mes: {hoy.replace(day=1).isoformat()}
Semana calendario actual: del {inicio_semana.isoformat()} al
{(inicio_semana + timedelta(days=6)).isoformat()}
Próxima semana calendario: del {inicio_proxima_semana.isoformat()} al
{(inicio_proxima_semana + timedelta(days=6)).isoformat()}
Próximos días de la semana:
{dias_semana}

Para fechas relativas, usa estas fechas y no copies las fechas ilustrativas
de los ejemplos del prompt.
"""
    )


def responder_fecha_actual(mensaje: str, hoy: date) -> str | None:
    """Responde de forma determinista cuando preguntan la fecha o el día de hoy."""
    texto = normalizar_texto(mensaje)
    pregunta_dia = re.search(
        r"\b(?:que dia(?: de la semana)? es(?: hoy)?|que dia estamos)\b",
        texto,
    )
    pregunta_fecha = re.search(
        r"\b(?:que fecha es hoy|cual es la fecha de hoy|fecha de hoy)\b",
        texto,
    )
    if not pregunta_dia and not pregunta_fecha:
        return None

    dia = NOMBRES_DIAS[hoy.weekday()]
    fecha = f"{dia} {hoy.day} de {NOMBRES_MESES[hoy.month]} de {hoy.year}"
    if pregunta_dia and pregunta_fecha:
        return f"Hoy es {fecha}."
    if pregunta_fecha:
        return f"La fecha de hoy es {hoy.isoformat()}."
    return f"Hoy es {dia}."


class AgentSession:
    """Sesión de agenda independiente del proveedor de modelo."""

    def __init__(
        self,
        config: ProviderConfig,
        agenda: AgendaRepository,
        *,
        finance=None,
        provider: LLMProvider | None = None,
        max_tool_rounds: int | None = None,
        max_history_messages: int | None = None,
        today_factory: Callable[[], date] | None = None,
    ) -> None:
        self.provider_config = config
        self.provider = provider or get_provider(config)
        self._validar_proveedor(self.provider)

        self.agenda = agenda
        self.toolbox = Toolbox(agenda, finance)
        self.tools = self.toolbox.specs()
        self.functions = {tool.name: tool for tool in self.tools}

        self.guard_state = GuardState()
        self.max_tool_rounds = max_tool_rounds or MAX_TOOL_ROUNDS
        self.max_history_messages = max_history_messages or MAX_HISTORY_MESSAGES
        self.messages: list[Message] = []
        self._today = today_factory or (lambda: datetime.now(TIME_ZONE).date())
        self._refrescar_system_prompt()

    def switch_model(
        self,
        config: ProviderConfig,
        *,
        provider: LLMProvider | None = None,
    ) -> None:
        """Cambia de modelo conservando el historial de la conversación."""

        nuevo_proveedor = provider or get_provider(config)
        self._validar_proveedor(nuevo_proveedor)
        self.provider = nuevo_proveedor
        self.provider_config = config

    def reset(self) -> None:
        """Borra la conversación y el estado temporal de la agenda."""

        self.messages = []
        self.guard_state = GuardState()
        self.toolbox.requested_date = None
        self.toolbox.referencia_hoy = None
        self.toolbox.user_specified_time = False
        self.toolbox.pending_finance = None
        self._refrescar_system_prompt()

    def send(self, mensaje: str) -> str:
        """Envía un mensaje y ejecuta las herramientas que pida el modelo."""

        self._refrescar_system_prompt()
        hoy = self._today()
        self.toolbox.requested_date = None
        self.toolbox.referencia_hoy = hoy
        self.toolbox.user_specified_time = False

        respuesta_fecha = responder_fecha_actual(mensaje, hoy)
        if respuesta_fecha is not None:
            self._guardar_intercambio(mensaje, respuesta_fecha)
            return respuesta_fecha

        respuesta_financiera = manejar_confirmacion_financiera(
            self.toolbox,
            mensaje,
        )
        if respuesta_financiera is not None:
            self._guardar_intercambio(mensaje, respuesta_financiera)
            return respuesta_financiera

        if not es_intencion_financiera(mensaje):
            respuesta_mover = manejar_solicitud_mover(
                self.toolbox,
                self.guard_state,
                mensaje,
                hoy,
            )
            if respuesta_mover is not None:
                self._guardar_intercambio(mensaje, respuesta_mover)
                return respuesta_mover

            alcance_pendientes = tipo_consulta_pendientes(mensaje)
            rango_semana = resolver_rango_semana(mensaje, hoy)
            texto_normalizado = normalizar_texto(mensaje)
            consulta_semanal_directa = bool(
                re.search(
                    r"\b(?:que|cual|cuales|dime|muestra|ver|consulta|revisa|hay|"
                    r"tengo|tienes|agenda|pendientes?|actividades|eventos)\b",
                    texto_normalizado,
                )
            )
            consulta_seguimiento_semana = (
                rango_semana is not None
                and any(
                    re.search(r"\bsemana\b", normalizar_texto(item.content))
                    for item in self.messages[-6:]
                )
                and bool(
                    re.search(
                        r"\b(?:y|para|dime|muestra|revisa)\b",
                        texto_normalizado,
                    )
                )
                and not re.search(
                    r"\b(?:crear|crea|agregar|agrega|anotar|anota|programar|programa|"
                    r"mover|mueve|cambiar|cambia|reprogramar|reprograma|eliminar|"
                    r"elimina|borrar|borra)\b",
                    texto_normalizado,
                )
            )
            if rango_semana is not None and (
                alcance_pendientes is not None
                or es_consulta_agenda_semana(mensaje)
                or consulta_semanal_directa
                or consulta_seguimiento_semana
            ):
                pendiente_actual = bool(
                    re.search(
                        r"\b(?:pendiente|pendientes|por hacer|sin terminar)\b",
                        texto_normalizado,
                    )
                )
                pendiente_previo = consulta_seguimiento_semana and any(
                    item.role == "user"
                    and re.search(
                        r"\b(?:pendiente|pendientes|por hacer|sin terminar)\b",
                        normalizar_texto(item.content),
                    )
                    for item in self.messages[-6:]
                )
                estado = "Pendiente" if pendiente_actual or pendiente_previo else None
                tareas = self.toolbox.consultar_agenda(
                    fecha_desde=rango_semana[0].isoformat(),
                    fecha_hasta=rango_semana[1].isoformat(),
                    estado=estado,
                )
                if estado:
                    respuesta = formatear_pendientes(
                        tareas,
                        "semana",
                        rango_semana,
                    )
                else:
                    respuesta = formatear_agenda_semana(tareas, hoy, rango_semana)
                self._guardar_intercambio(mensaje, respuesta)
                return respuesta

            if alcance_pendientes is not None:
                if alcance_pendientes == "hoy":
                    tareas = self.toolbox.revisar_pendientes_hoy(hoy)
                elif alcance_pendientes == "semana":
                    tareas = self.toolbox.revisar_pendientes_semana()
                else:
                    tareas = self.toolbox.revisar_tareas_pendientes()
                respuesta = formatear_pendientes(tareas, alcance_pendientes)
                self._guardar_intercambio(mensaje, respuesta)
                return respuesta

            if es_consulta_agenda_semana(mensaje):
                tareas = self.toolbox.revisar_tareas_semana()
                respuesta = formatear_agenda_semana(tareas, hoy)
                self._guardar_intercambio(mensaje, respuesta)
                return respuesta

        if self._es_consulta_rapida(mensaje):
            respuesta = self._responder_consulta_rapida(mensaje)
            self._guardar_intercambio(mensaje, respuesta)
            return respuesta

        self.toolbox.requested_date = resolver_fecha_usuario(mensaje, hoy)
        self.toolbox.user_specified_time = bool(
            re.search(
                r"\ba\s+las?\s+\d{1,2}(?::\d{2})?"
                r"|\bde\s+\d{1,2}(?::\d{2})?\s+a\s+\d{1,2}(?::\d{2})?"
                r"|\b\d{1,2}:\d{2}\b"
                r"|\b\d{1,2}\s*(?:am|pm|h|hrs?)\b",
                normalizar_texto(mensaje),
            )
        )

        indice_turno = len(self.messages)
        self.messages.append(Message(role="user", content=mensaje))

        try:
            return self._ejecutar_turno()
        except Exception:
            del self.messages[indice_turno:]
            raise

    def _ejecutar_turno(self) -> str:
        self._recortar_historial()
        for _ronda in range(self.max_tool_rounds):
            respuesta = self.provider.complete(self.messages, self.tools)
            self.messages.append(
                Message(
                    role="assistant",
                    content=respuesta.content,
                    tool_calls=respuesta.tool_calls,
                )
            )

            if not respuesta.tool_calls:
                self._recortar_historial()
                return respuesta.content

            self._responder_tool_calls(respuesta.tool_calls)

        contenido = (
            "No pude completar la solicitud: se alcanzó el límite de "
            f"{self.max_tool_rounds} rondas de herramientas en un turno."
        )
        self.messages.append(Message(role="assistant", content=contenido))
        self._recortar_historial()
        return contenido

    def _responder_tool_calls(self, tool_calls: list[ToolCall]) -> None:
        for tool_call in tool_calls:
            self.messages.append(
                Message(
                    role="tool",
                    content=self._ejecutar_herramienta(tool_call),
                    tool_call_id=tool_call.id,
                    name=tool_call.name,
                )
            )

    def _ejecutar_herramienta(self, tool_call: ToolCall) -> str:
        herramienta = self.functions.get(tool_call.name)
        if herramienta is None:
            return (
                f"ERROR: el modelo pidió una herramienta desconocida: "
                f"'{tool_call.name}'. Usa únicamente las herramientas "
                "disponibles."
            )

        argumentos = tool_call.arguments
        if isinstance(argumentos, str):
            try:
                argumentos = json.loads(argumentos)
            except json.JSONDecodeError:
                return (
                    f"ERROR: los argumentos de '{tool_call.name}' no son "
                    f"JSON válido: {argumentos}"
                )

        if not isinstance(argumentos, dict):
            return f"ERROR: los argumentos de '{tool_call.name}' deben ser un objeto."

        try:
            resultado = herramienta.func(**argumentos)
        except Exception as error:  # noqa: BLE001
            return (
                f"ERROR al ejecutar '{tool_call.name}': {type(error).__name__}: {error}"
            )

        if isinstance(resultado, str):
            return resultado

        return json.dumps(resultado, ensure_ascii=False, default=str)

    def _guardar_intercambio(self, mensaje: str, respuesta: str) -> None:
        self.messages.append(Message(role="user", content=mensaje))
        self.messages.append(Message(role="assistant", content=respuesta))
        self._recortar_historial()

    @staticmethod
    def _es_consulta_rapida(mensaje: str) -> bool:
        texto = mensaje.strip()
        return bool(
            texto
            and len(texto) <= QUICK_MESSAGE_MAX_CHARS
            and FULL_AGENT_KEYWORDS.search(texto) is None
        )

    def _responder_consulta_rapida(self, mensaje: str) -> str:
        contexto = [
            Message(role=item.role, content=item.content[:1000])
            for item in self.messages[-4:]
            if item.role in {"user", "assistant"} and item.content
        ]
        mensajes = [
            Message(
                role="system",
                content=(
                    "Eres Gem, el asistente de TAMAO. Responde en español, "
                    "de forma breve y directa. No tienes herramientas en este "
                    "modo y no debes afirmar que realizaste acciones externas."
                ),
            ),
            *contexto,
            Message(role="user", content=mensaje),
        ]
        respuesta = self.provider.complete(mensajes, [])
        return respuesta.content or "No pude generar una respuesta."

    def _refrescar_system_prompt(self) -> None:
        hoy = self._today()
        contenido = construir_instrucciones(hoy, self.agenda)

        if self.messages and self.messages[0].role == "system":
            self.messages[0].content = contenido
        else:
            self.messages.insert(
                0,
                Message(role="system", content=contenido),
            )

    def _recortar_historial(self) -> None:
        while len(self.messages) > self.max_history_messages:
            inicio = next(
                (
                    indice
                    for indice, mensaje in enumerate(self.messages)
                    if indice > 0 and mensaje.role == "user"
                ),
                None,
            )
            if inicio is None:
                return

            fin = next(
                (
                    indice
                    for indice in range(inicio + 1, len(self.messages))
                    if self.messages[indice].role == "user"
                ),
                None,
            )
            if fin is None:
                return

            del self.messages[inicio:fin]

    @staticmethod
    def _validar_proveedor(provider: LLMProvider) -> None:
        validar = getattr(provider, "validate", None)
        if callable(validar):
            validar()
