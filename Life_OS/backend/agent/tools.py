from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.agent.guards import (
    NOMBRES_DIAS,
    NOMBRES_MESES,
    ajustar_fecha_herramienta,
    normalizar_texto,
)
from backend.providers.base import ToolSpec
from backend.repositories.agenda import AgendaRepository
from backend.services.availability import consultar_disponibilidad
from backend.services.finance import FinanceService

ESTADOS = ["Pendiente", "En proceso", "Completado"]
TIPOS = ["Nota", "Tarea", "Evaluación", "Evento"]
AREAS = ["Personal", "Académica"]
ZONA_HORARIA = ZoneInfo("America/Mexico_City")
PERIODOS = (
    "hoy",
    "ayer",
    "esta_semana",
    "este_mes",
    "ultimos_7_dias",
    "ultimos_30_dias",
)
ORDENES = ("reciente", "fecha_asc", "monto_desc", "monto_asc")


def _hoy() -> date:
    return datetime.now(ZONA_HORARIA).date()


class Toolbox:
    """Herramientas de Notion con el estado de fechas de la sesión."""

    def __init__(
        self,
        agenda: AgendaRepository,
        finance: FinanceService | None = None,
    ) -> None:
        self.agenda = agenda
        self.finance = finance or FinanceService()
        self.requested_date: date | None = None
        self.referencia_hoy: date | None = None
        self.user_specified_time = False
        self.pending_finance: dict | None = None

    @staticmethod
    def _detalle_creacion(
        nombre: str,
        fecha_inicio: str,
        fecha_fin: str,
        estado: str,
        tipo: str,
        area: str,
        descripcion: str,
    ) -> str:
        partes = [f"nombre: {nombre}"]
        inicio = None
        if fecha_inicio:
            try:
                inicio = datetime.fromisoformat(fecha_inicio)
            except ValueError:
                inicio = None
        if inicio is not None:
            dia = NOMBRES_DIAS[inicio.weekday()]
            fecha = (
                f"{dia} {inicio.day} de {NOMBRES_MESES[inicio.month]} de {inicio.year}"
            )
            partes.append(f"día: {fecha} ({inicio.date().isoformat()})")
            if "T" in fecha_inicio:
                partes.append(f"hora: {inicio.strftime('%H:%M')}")
        if fecha_fin and "T" in fecha_fin:
            try:
                fin = datetime.fromisoformat(fecha_fin)
                partes.append(f"hasta: {fin.strftime('%H:%M')}")
            except ValueError:
                pass
        if estado:
            partes.append(f"estado: {estado}")
        if tipo:
            partes.append(f"tipo: {tipo}")
        if area:
            partes.append(f"área: {area}")
        if descripcion:
            partes.append(f"descripción: {descripcion}")
        return "; ".join(partes)

    def crear_tarea(
        self,
        nombre: str,
        fecha_inicio: str = "",
        fecha_fin: str = "",
        estado: str = "Pendiente",
        tipo: str = "",
        area: str = "",
        descripcion: str = "",
    ) -> str:
        if self.requested_date is not None:
            fecha_inicio = (
                ajustar_fecha_herramienta(
                    fecha_inicio,
                    self.requested_date,
                    preservar_hora=self.user_specified_time,
                )
                or ""
            )
            if self.user_specified_time:
                fecha_fin = (
                    ajustar_fecha_herramienta(
                        fecha_fin,
                        self.requested_date,
                        preservar_hora=True,
                    )
                    or ""
                )
            else:
                fecha_fin = ""

        respuesta = self.agenda.crear_tarea(
            nombre=nombre,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=estado,
            tipo=tipo,
            area=area,
            descripcion=descripcion,
        )
        if not respuesta.startswith("Éxito"):
            return respuesta
        detalles = self._detalle_creacion(
            nombre,
            fecha_inicio,
            fecha_fin,
            estado,
            tipo,
            area,
            descripcion,
        )
        return f"{respuesta} Detalles: {detalles}."

    def obtener_tarea_por_nombre(self, nombre_tarea: str) -> dict:
        return self.agenda.obtener_tarea_por_nombre(nombre_tarea)

    def modificar_tarea_por_nombre(
        self,
        nombre_tarea: str,
        nombre: str | None = None,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
        estado: str | None = None,
        tipo: str | None = None,
        area: str | None = None,
        descripcion: str | None = None,
    ) -> str:
        if self.requested_date is not None and fecha_inicio is not None:
            fecha_inicio = ajustar_fecha_herramienta(
                fecha_inicio,
                self.requested_date,
                preservar_hora=True,
            )
            if fecha_fin is not None:
                fecha_fin = ajustar_fecha_herramienta(
                    fecha_fin,
                    self.requested_date,
                    preservar_hora=True,
                )

        return self.agenda.modificar_tarea_por_nombre(
            nombre_tarea=nombre_tarea,
            nombre=nombre,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=estado,
            tipo=tipo,
            area=area,
            descripcion=descripcion,
        )

    def eliminar_tarea_por_nombre(self, nombre_tarea: str) -> str:
        return self.agenda.eliminar_tarea_por_nombre(nombre_tarea)

    def revisar_tareas_semana(self) -> list[dict]:
        """Consulta las tareas con fecha durante los próximos siete días."""
        return self.agenda.obtener_tareas_semana()

    def revisar_pendientes_semana(self) -> list[dict]:
        """Lista las tareas Pendientes con fecha en los próximos siete días."""
        return [
            tarea
            for tarea in self.agenda.obtener_tareas_semana()
            if (tarea.get("estado") or "").casefold() == "pendiente"
        ]

    @staticmethod
    def _fecha(valor: str | None) -> date | None:
        if not valor:
            return None
        try:
            return date.fromisoformat(str(valor)[:10])
        except ValueError:
            return None

    def revisar_pendientes_hoy(self, hoy: date) -> list[dict]:
        """Lista las tareas Pendientes que abarcan la fecha indicada."""
        resultado = []
        for tarea in self.agenda.obtener_tareas_semana():
            if (tarea.get("estado") or "").casefold() != "pendiente":
                continue
            inicio = self._fecha(tarea.get("fecha_inicio"))
            if inicio is None:
                continue
            fin = self._fecha(tarea.get("fecha_fin")) or inicio
            if inicio <= hoy <= fin:
                resultado.append(tarea)
        return resultado

    def revisar_tareas_pendientes(self) -> list[dict]:
        """Lista todas las tareas cuyo estado es Pendiente."""
        return self.agenda.obtener_tareas_pendientes()

    def consultar_agenda(
        self,
        fecha_desde: str | None = None,
        fecha_hasta: str | None = None,
        estado: str | None = None,
        nombre: str | None = None,
    ) -> list[dict]:
        """Consulta tareas por rango, estado y nombre, sin cambiar la agenda."""
        hoy = self.referencia_hoy or _hoy()
        desde = date.fromisoformat(fecha_desde) if fecha_desde else hoy
        hasta = date.fromisoformat(fecha_hasta) if fecha_hasta else desde + timedelta(days=7)
        if desde > hasta:
            raise ValueError("fecha_desde debe ser anterior o igual a fecha_hasta.")

        obtener_rango = getattr(self.agenda, "obtener_tareas_rango", None)
        if callable(obtener_rango):
            tareas = obtener_rango(desde.isoformat(), hasta.isoformat())
        else:
            obtener_todas = getattr(self.agenda, "obtener_tareas_todas", None)
            tareas = (
                obtener_todas()
                if callable(obtener_todas)
                else self.agenda.obtener_tareas_semana()
            )
            tareas = [
                tarea
                for tarea in tareas
                if (inicio := self._fecha(tarea.get("fecha_inicio"))) is not None
                and inicio <= hasta
                and (fin := self._fecha(tarea.get("fecha_fin")) or inicio) >= desde
            ]

        if estado:
            estado_normalizado = normalizar_texto(estado)
            tareas = [
                tarea
                for tarea in tareas
                if normalizar_texto(str(tarea.get("estado") or ""))
                == estado_normalizado
            ]
        if nombre:
            nombre_normalizado = normalizar_texto(nombre)
            tareas = [
                tarea
                for tarea in tareas
                if nombre_normalizado
                in normalizar_texto(str(tarea.get("nombre") or ""))
            ]
        return tareas

    def consultar_disponibilidad(
        self,
        fecha: str,
        duracion_minutos: int = 30,
    ) -> dict:
        """Devuelve brechas reales entre actividades con horario conocido."""
        dia = fecha or (self.requested_date.isoformat() if self.requested_date else "")
        obtener_todas = getattr(self.agenda, "obtener_tareas_todas", None)
        if obtener_todas:
            tareas = obtener_todas()
        else:
            tareas = self.agenda.obtener_tareas_semana()
        return consultar_disponibilidad(dia, duracion_minutos, tareas)

    def _resolver_movimiento(
        self,
        transaction_id: str,
        concepto: str,
    ) -> tuple[str | None, dict | None]:
        if transaction_id:
            return transaction_id, None

        texto = str(concepto or "").strip().casefold()
        if not texto:
            return None, {
                "error": (
                    "Falta identificar el movimiento: da un id o un concepto claro."
                )
            }

        candidatos = [
            movimiento
            for movimiento in self.finance.listar(limite=100)
            if texto in str(movimiento.get("concepto") or "").casefold()
        ]
        if len(candidatos) == 1:
            return candidatos[0]["id"], None
        if len(candidatos) > 1:
            return None, {
                "error": (
                    "Hay varios movimientos que coinciden; pide el id o más detalles."
                ),
                "candidatos": [
                    {
                        "id": movimiento["id"],
                        "concepto": movimiento["concepto"],
                        "fecha": movimiento["fecha"],
                        "monto_centavos": movimiento["monto_centavos"],
                    }
                    for movimiento in candidatos[:5]
                ],
            }
        return None, {"error": "No encontré un movimiento con ese concepto."}

    def registrar_gasto(
        self,
        monto,
        concepto: str,
        fecha: str = "",
        categoria: str = "",
        descripcion: str = "",
    ) -> dict:
        dia = fecha or (self.requested_date.isoformat() if self.requested_date else "")
        return self.finance.registrar(
            "gasto",
            monto,
            concepto,
            fecha=dia,
            categoria=categoria,
            descripcion=descripcion,
        )

    def registrar_ingreso(
        self,
        monto,
        concepto: str,
        fecha: str = "",
        categoria: str = "",
        descripcion: str = "",
    ) -> dict:
        dia = fecha or (self.requested_date.isoformat() if self.requested_date else "")
        return self.finance.registrar(
            "ingreso",
            monto,
            concepto,
            fecha=dia,
            categoria=categoria,
            descripcion=descripcion,
        )

    def _referencia_financiera(self) -> date:
        return self.requested_date or self.referencia_hoy or _hoy()

    def _fecha_financiera(self, valor: str, referencia: date) -> date:
        texto = str(valor or "").strip()
        normalizado = normalizar_texto(texto)
        relativos = {
            "hoy": referencia,
            "ayer": referencia - timedelta(days=1),
            "manana": referencia + timedelta(days=1),
            "pasado manana": referencia + timedelta(days=2),
            "anteayer": referencia - timedelta(days=2),
        }
        if normalizado in relativos:
            return relativos[normalizado]
        try:
            return date.fromisoformat(texto[:10])
        except ValueError as error:
            raise ValueError(
                "La fecha debe ser YYYY-MM-DD o hoy/ayer/mañana/pasado mañana."
            ) from error

    def _periodo_financiero(self, periodo: str) -> str:
        valor = normalizar_texto(str(periodo or "")).strip().replace(" ", "_")
        alias = {
            "semana": "esta_semana",
            "esta_semana": "esta_semana",
            "mes": "este_mes",
            "este_mes": "este_mes",
            "ultimos7dias": "ultimos_7_dias",
            "ultimos30dias": "ultimos_30_dias",
        }
        valor = alias.get(valor, valor)
        if valor not in PERIODOS:
            raise ValueError(f"Periodo no válido: {periodo}")
        return valor

    def _rango_financiero(
        self,
        *,
        dias: int,
        fecha: str,
        fecha_desde: str,
        fecha_hasta: str,
        periodo: str,
        referencia: date,
        dias_default: int,
        referencia_explicita: bool = False,
    ) -> tuple[str, str, int]:
        if fecha:
            fin = self._fecha_financiera(fecha, referencia)
            desde = fin
        elif fecha_hasta:
            fin = self._fecha_financiera(fecha_hasta, referencia)
            desde = (
                self._fecha_financiera(fecha_desde, referencia) if fecha_desde else fin
            )
        elif fecha_desde:
            desde = self._fecha_financiera(fecha_desde, referencia)
            fin = referencia
        elif periodo:
            periodo_normalizado = self._periodo_financiero(periodo)
            fin = referencia
            if periodo_normalizado == "ayer":
                fin = referencia - timedelta(days=1)
                desde = fin
            elif periodo_normalizado == "esta_semana":
                desde = fin - timedelta(days=fin.weekday())
            elif periodo_normalizado == "este_mes":
                desde = fin.replace(day=1)
            elif periodo_normalizado == "ultimos_7_dias":
                desde = fin - timedelta(days=6)
            elif periodo_normalizado == "ultimos_30_dias":
                desde = fin - timedelta(days=29)
            else:
                desde = fin
        else:
            fin = referencia
            if referencia_explicita and not dias:
                desde = fin
            else:
                cantidad = max(1, int(dias or dias_default))
                desde = fin - timedelta(days=cantidad - 1)
        if desde > fin:
            raise ValueError("fecha_desde no puede ser posterior a fecha_hasta.")
        return desde.isoformat(), fin.isoformat(), (fin - desde).days + 1

    def _ordenar_movimientos(
        self,
        movimientos: list[dict],
        orden: str,
    ) -> list[dict]:
        valor = normalizar_texto(str(orden or "")).strip().replace(" ", "_")
        if valor not in ORDENES:
            raise ValueError(f"Orden no válido: {orden}")
        if valor == "fecha_asc":
            return sorted(
                movimientos,
                key=lambda item: (
                    item.get("fecha") or "",
                    item.get("creado_en") or "",
                ),
            )
        if valor in {"monto_desc", "monto_asc"}:
            return sorted(
                movimientos,
                key=lambda item: int(item.get("monto_centavos") or 0),
                reverse=valor == "monto_desc",
            )
        return movimientos

    def _contexto_financiero(
        self,
        *,
        dias: int,
        fecha: str,
        fecha_desde: str,
        fecha_hasta: str,
        periodo: str,
        dias_default: int,
    ) -> tuple[date, str, str, int]:
        referencia = self._referencia_financiera()
        desde, hasta, calculados = self._rango_financiero(
            dias=dias,
            fecha=fecha,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            periodo=periodo,
            referencia=referencia,
            dias_default=dias_default,
            referencia_explicita=self.requested_date is not None,
        )
        return date.fromisoformat(hasta), desde, hasta, calculados

    def consultar_movimientos(
        self,
        tipo: str = "",
        categoria: str = "",
        fecha: str = "",
        dias: int = 0,
        periodo: str = "",
        fecha_desde: str = "",
        fecha_hasta: str = "",
        orden: str = "reciente",
        limite: int = 20,
    ) -> list[dict]:
        _, desde, hasta, _ = self._contexto_financiero(
            dias=dias,
            fecha=fecha,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            periodo=periodo,
            dias_default=3650,
        )
        movimientos = self.finance.listar(
            tipo=tipo or None,
            categoria=categoria or None,
            fecha_desde=desde,
            fecha_hasta=hasta,
        )
        movimientos = self._ordenar_movimientos(movimientos, orden or "reciente")
        return movimientos[: max(1, min(int(limite or 20), 100))]

    def resumen_financiero(
        self,
        dias: int = 0,
        *,
        tipo: str = "",
        categoria: str = "",
        fecha: str = "",
        periodo: str = "",
        fecha_desde: str = "",
        fecha_hasta: str = "",
    ) -> dict:
        fin, desde, hasta, calculados = self._contexto_financiero(
            dias=dias,
            fecha=fecha,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            periodo=periodo,
            dias_default=30,
        )
        return self.finance.resumen(
            calculados,
            tipo=tipo,
            categoria=categoria,
            fecha_desde=desde,
            fecha_hasta=hasta,
            fin=fin,
        )

    def analizar_finanzas(
        self,
        dias: int = 0,
        *,
        tipo: str = "",
        categoria: str = "",
        fecha: str = "",
        periodo: str = "",
        fecha_desde: str = "",
        fecha_hasta: str = "",
    ) -> dict:
        fin, desde, hasta, calculados = self._contexto_financiero(
            dias=dias,
            fecha=fecha,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            periodo=periodo,
            dias_default=30,
        )
        return self.finance.analizar(
            calculados,
            tipo=tipo,
            categoria=categoria,
            fecha_desde=desde,
            fecha_hasta=hasta,
            fin=fin,
        )

    def corregir_movimiento(
        self,
        cambios: dict | None = None,
        transaction_id: str = "",
        concepto: str = "",
        monto=None,
        fecha: str = "",
        categoria: str = "",
        descripcion: str = "",
    ) -> dict:
        valores = dict(cambios or {})
        if monto is not None and "monto" not in valores:
            valores["monto"] = monto
        for clave, valor in (
            ("fecha", fecha),
            ("categoria", categoria),
            ("descripcion", descripcion),
        ):
            if valor and clave not in valores:
                valores[clave] = valor
        if not valores:
            return {"error": "No indicaste qué corregir del movimiento."}

        identificador, error = self._resolver_movimiento(transaction_id, concepto)
        if error:
            return error

        self.pending_finance = {
            "accion": "corregir",
            "transaction_id": identificador,
            "concepto": concepto,
            "cambios": valores,
        }
        return {
            "requiere_confirmacion": True,
            "mensaje": (
                f"¿Confirmas corregir el movimiento '{concepto or identificador}' "
                f"con {valores}?"
            ),
        }

    def eliminar_movimiento(
        self,
        transaction_id: str = "",
        concepto: str = "",
    ) -> dict:
        identificador, error = self._resolver_movimiento(transaction_id, concepto)
        if error:
            return error

        self.pending_finance = {
            "accion": "eliminar",
            "transaction_id": identificador,
            "concepto": concepto,
        }
        return {
            "requiere_confirmacion": True,
            "mensaje": (
                f"¿Confirmas eliminar el movimiento '{concepto or identificador}'?"
            ),
        }

    def confirmar_accion_financiera(self) -> dict | None:
        pendiente = self.pending_finance
        if not pendiente:
            return None

        self.pending_finance = None
        if pendiente["accion"] == "corregir":
            return self.finance.corregir(
                pendiente["transaction_id"] or "",
                pendiente["cambios"],
            )
        if pendiente["accion"] == "eliminar":
            return self.finance.eliminar(pendiente["transaction_id"] or "")
        return None

    def specs(self) -> list[ToolSpec]:
        filtros = {
            "tipo": {
                "type": "string",
                "enum": ["gasto", "ingreso"],
                "description": "Tipo de movimiento; omítelo para ambos.",
            },
            "categoria": {
                "type": "string",
                "description": "Categoría exacta, por ejemplo Comida.",
            },
            "fecha": {
                "type": "string",
                "description": (
                    "Un día: YYYY-MM-DD, hoy, ayer, mañana o pasado mañana."
                ),
            },
            "dias": {
                "type": "integer",
                "description": "Últimos N días hasta la fecha indicada.",
            },
            "periodo": {
                "type": "string",
                "enum": list(PERIODOS),
                "description": "Atajo de fechas; tiene prioridad sobre dias.",
            },
            "fecha_desde": {
                "type": "string",
                "description": "Inicio explícito YYYY-MM-DD.",
            },
            "fecha_hasta": {
                "type": "string",
                "description": "Fin explícito YYYY-MM-DD.",
            },
        }
        return [
            ToolSpec(
                name="crear_tarea",
                description=(
                    "Crea una nueva tarea, evento, nota, evaluación o registro "
                    "en la agenda de Notion."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "nombre": {
                            "type": "string",
                            "description": "Nombre de la tarea.",
                        },
                        "fecha_inicio": {
                            "type": "string",
                            "description": (
                                "Fecha y hora de inicio en formato ISO 8601. "
                                "Vacío si no aplica."
                            ),
                        },
                        "fecha_fin": {
                            "type": "string",
                            "description": (
                                "Fecha y hora de fin en formato ISO 8601. "
                                "Vacío si no aplica."
                            ),
                        },
                        "estado": {
                            "type": "string",
                            "description": "Estado de la tarea.",
                            "enum": ESTADOS,
                        },
                        "tipo": {
                            "type": "string",
                            "description": "Tipo de actividad.",
                            "enum": TIPOS,
                        },
                        "area": {
                            "type": "string",
                            "description": "Área a la que pertenece.",
                            "enum": AREAS,
                        },
                        "descripcion": {
                            "type": "string",
                            "description": "Descripción adicional.",
                        },
                    },
                    "required": ["nombre"],
                },
                func=self.crear_tarea,
            ),
            ToolSpec(
                name="obtener_tarea_por_nombre",
                description=(
                    "Busca una tarea por nombre y devuelve sus propiedades actuales."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "nombre_tarea": {
                            "type": "string",
                            "description": "Nombre exacto de la tarea.",
                        },
                    },
                    "required": ["nombre_tarea"],
                },
                func=self.obtener_tarea_por_nombre,
            ),
            ToolSpec(
                name="modificar_tarea_por_nombre",
                description=(
                    "Busca una tarea por nombre y modifica únicamente las "
                    "propiedades indicadas."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "nombre_tarea": {
                            "type": "string",
                            "description": "Nombre actual de la tarea.",
                        },
                        "nombre": {
                            "type": "string",
                            "description": "Nuevo nombre de la tarea.",
                        },
                        "fecha_inicio": {
                            "type": "string",
                            "description": "Nueva fecha de inicio ISO 8601.",
                        },
                        "fecha_fin": {
                            "type": "string",
                            "description": "Nueva fecha de fin ISO 8601.",
                        },
                        "estado": {
                            "type": "string",
                            "description": "Nuevo estado.",
                            "enum": ESTADOS,
                        },
                        "tipo": {
                            "type": "string",
                            "description": "Nuevo tipo.",
                            "enum": TIPOS,
                        },
                        "area": {
                            "type": "string",
                            "description": "Nueva área.",
                            "enum": AREAS,
                        },
                        "descripcion": {
                            "type": "string",
                            "description": "Nueva descripción.",
                        },
                    },
                    "required": ["nombre_tarea"],
                },
                func=self.modificar_tarea_por_nombre,
            ),
            ToolSpec(
                name="eliminar_tarea_por_nombre",
                description=("Busca una tarea por nombre y la archiva en Notion."),
                parameters={
                    "type": "object",
                    "properties": {
                        "nombre_tarea": {
                            "type": "string",
                            "description": "Nombre exacto de la tarea.",
                        },
                    },
                    "required": ["nombre_tarea"],
                },
                func=self.eliminar_tarea_por_nombre,
            ),
            ToolSpec(
                name="revisar_tareas_semana",
                description=(
                    "Consulta las tareas programadas desde hoy hasta siete "
                    "días después, inclusive."
                ),
                parameters={
                    "type": "object",
                    "properties": {},
                },
                func=self.revisar_tareas_semana,
            ),
            ToolSpec(
                name="revisar_pendientes_semana",
                description=(
                    "Consulta únicamente las tareas Pendientes programadas "
                    "durante los próximos siete días."
                ),
                parameters={
                    "type": "object",
                    "properties": {},
                },
                func=self.revisar_pendientes_semana,
            ),
            ToolSpec(
                name="revisar_tareas_pendientes",
                description=(
                    "Consulta todas las tareas Pendientes, sin limitar la fecha."
                ),
                parameters={
                    "type": "object",
                    "properties": {},
                },
                func=self.revisar_tareas_pendientes,
            ),
            ToolSpec(
                name="consultar_agenda",
                description=(
                    "Consulta las tareas de Notion por periodo, estado y nombre. "
                    "Úsala para cualquier rango o filtro que no sea simplemente "
                    "los próximos siete días: por ejemplo, otra semana, fechas "
                    "concretas, solo pendientes/completadas o una tarea por nombre. "
                    "Resuelve fechas relativas usando la fecha local actual y el "
                    "contexto de la conversación. Si el usuario dice 'la siguiente' "
                    "o 'esa semana', interpreta el seguimiento con el turno anterior "
                    "y envía fechas YYYY-MM-DD. Sin fechas consulta desde hoy hasta "
                    "siete días después. Es de solo lectura."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "fecha_desde": {
                            "type": "string",
                            "description": "Inicio inclusivo YYYY-MM-DD.",
                        },
                        "fecha_hasta": {
                            "type": "string",
                            "description": "Fin inclusivo YYYY-MM-DD.",
                        },
                        "estado": {
                            "type": "string",
                            "description": "Estado como Pendiente, En proceso o Completado.",
                        },
                        "nombre": {
                            "type": "string",
                            "description": "Nombre completo o fragmento del nombre.",
                        },
                    },
                },
                func=self.consultar_agenda,
            ),
            ToolSpec(
                name="consultar_disponibilidad",
                description=(
                    "Consulta brechas de tiempo reales entre actividades con "
                    "horario conocido para una fecha y duración determinadas. "
                    "No crea ni modifica tareas."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "fecha": {
                            "type": "string",
                            "description": "Fecha en formato YYYY-MM-DD.",
                        },
                        "duracion_minutos": {
                            "type": "integer",
                            "description": "Duración requerida en minutos.",
                        },
                    },
                    "required": ["fecha", "duracion_minutos"],
                },
                func=self.consultar_disponibilidad,
            ),
            ToolSpec(
                name="registrar_gasto",
                description=(
                    "Guarda un gasto en la base financiera local y la replica "
                    "en Notion. No crea tareas."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "monto": {
                            "type": "string",
                            "description": (
                                "Monto positivo, por ejemplo 250 o '250 pesos'."
                            ),
                        },
                        "concepto": {
                            "type": "string",
                            "description": "Concepto del gasto.",
                        },
                        "fecha": {"type": "string", "description": "YYYY-MM-DD."},
                        "categoria": {
                            "type": "string",
                            "description": "Categoría opcional.",
                        },
                        "descripcion": {
                            "type": "string",
                            "description": "Detalle opcional.",
                        },
                    },
                    "required": ["monto", "concepto"],
                },
                func=self.registrar_gasto,
            ),
            ToolSpec(
                name="registrar_ingreso",
                description=(
                    "Guarda un ingreso en la base financiera local y lo replica "
                    "en Notion. No crea tareas."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "monto": {
                            "type": "string",
                            "description": "Monto positivo, por ejemplo 2500.",
                        },
                        "concepto": {
                            "type": "string",
                            "description": "Concepto del ingreso.",
                        },
                        "fecha": {"type": "string", "description": "YYYY-MM-DD."},
                        "categoria": {
                            "type": "string",
                            "description": "Categoría opcional.",
                        },
                        "descripcion": {
                            "type": "string",
                            "description": "Detalle opcional.",
                        },
                    },
                    "required": ["monto", "concepto"],
                },
                func=self.registrar_ingreso,
            ),
            ToolSpec(
                name="consultar_movimientos",
                description=(
                    "Lista gastos e ingresos con filtros de tipo, categoría y fecha."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        **filtros,
                        "orden": {
                            "type": "string",
                            "enum": list(ORDENES),
                            "description": "Orden de la lista.",
                        },
                        "limite": {
                            "type": "integer",
                            "description": "Máximo de resultados, hasta 100.",
                        },
                    },
                },
                func=self.consultar_movimientos,
            ),
            ToolSpec(
                name="resumen_financiero",
                description=(
                    "Resume ingresos, gastos, neto y categorías de un periodo."
                ),
                parameters={"type": "object", "properties": filtros},
                func=self.resumen_financiero,
            ),
            ToolSpec(
                name="analizar_finanzas",
                description=(
                    "Devuelve el día de mayor gasto, la categoría con más gasto, "
                    "el movimiento de mayor monto y rankings del periodo."
                ),
                parameters={"type": "object", "properties": filtros},
                func=self.analizar_finanzas,
            ),
            ToolSpec(
                name="corregir_movimiento",
                description=(
                    "Corrige un gasto o ingreso. Primero pide confirmación; "
                    "no modifica Notion hasta que el usuario confirme."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "transaction_id": {"type": "string"},
                        "concepto": {"type": "string"},
                        "cambios": {"type": "object"},
                        "monto": {"type": "string"},
                        "fecha": {"type": "string"},
                        "categoria": {"type": "string"},
                        "descripcion": {"type": "string"},
                    },
                },
                func=self.corregir_movimiento,
            ),
            ToolSpec(
                name="eliminar_movimiento",
                description=(
                    "Elimina un gasto o ingreso. Primero pide confirmación; "
                    "no modifica Notion hasta que el usuario confirme."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "transaction_id": {"type": "string"},
                        "concepto": {"type": "string"},
                    },
                },
                func=self.eliminar_movimiento,
            ),
        ]
