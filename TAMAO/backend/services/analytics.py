from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.storage import habits as habit_store
from backend.storage import tasks as task_store

TIME_ZONE = ZoneInfo("America/Mexico_City")


def _hoy() -> date:
    return datetime.now(TIME_ZONE).date()


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _fecha_evento(value: str | None) -> date | None:
    if not value:
        return None
    try:
        momento = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if momento.tzinfo is None:
        return momento.date()
    return momento.astimezone(TIME_ZONE).date()


def _completada(tarea: dict) -> bool:
    return "complet" in str(tarea.get("estado") or "").casefold()


def task_analytics(
    tareas: list[dict],
    dias: int = 7,
    today_factory=None,
    inicio_factory=None,
) -> dict:
    hoy = today_factory() if today_factory else _hoy()
    inicio = inicio_factory() if inicio_factory else hoy - timedelta(days=dias - 1)
    eventos = task_store.all_events()

    fechas_completadas = Counter(
        fecha
        for evento in eventos
        if (fecha := _fecha_evento(evento.get("completado_en"))) is not None
    )
    programadas_por_dia = Counter(
        fecha
        for tarea in tareas
        if (fecha := _date(tarea.get("fecha_inicio"))) is not None
    )

    completadas = sum(_completada(tarea) for tarea in tareas)
    pendientes = len(tareas) - completadas
    vencidas = sum(
        not _completada(tarea)
        and (inicio_tarea := _date(tarea.get("fecha_inicio"))) is not None
        and inicio_tarea < hoy
        for tarea in tareas
    )

    por_dia = []
    for desplazamiento in range(dias):
        dia = inicio + timedelta(days=desplazamiento)
        por_dia.append(
            {
                "fecha": dia.isoformat(),
                "programadas": programadas_por_dia[dia],
                "completadas": fechas_completadas[dia],
            }
        )

    por_semana = Counter(
        f"{fecha.isocalendar().year}-W{fecha.isocalendar().week:02d}"
        for fecha, cantidad in fechas_completadas.items()
        for _ in range(cantidad)
    )

    actual = sum(
        cantidad
        for fecha, cantidad in fechas_completadas.items()
        if inicio <= fecha <= hoy
    )
    anterior_inicio = inicio - timedelta(days=dias)
    anterior = sum(
        cantidad
        for fecha, cantidad in fechas_completadas.items()
        if anterior_inicio <= fecha < inicio
    )

    creadas = len(
        {
            evento["task_id"]
            for evento in eventos
            if (fecha := _fecha_evento(evento.get("creado_en"))) is not None
            and fecha >= inicio
        }
    )

    notas = []
    if completadas and not any(evento.get("completado_en") for evento in eventos):
        notas.append(
            "Las finalizaciones se cuentan del estado actual de Notion; "
            "aún no hay historial de cuándo se completaron."
        )
    if len(eventos) < 2:
        notas.append(
            "El historial local es reciente; las fechas de creación son "
            "aproximadas al primer registro observado."
        )

    return {
        "periodo": {
            "inicio": inicio.isoformat(),
            "fin": (inicio + timedelta(days=dias - 1)).isoformat(),
            "dias": dias,
        },
        "programadas": len(tareas),
        "completadas": completadas,
        "pendientes": pendientes,
        "vencidas": vencidas,
        "porcentaje": round(completadas / len(tareas) * 100) if tareas else 0,
        "creadas_registradas": creadas,
        "por_dia": por_dia,
        "por_semana": [
            {"semana": semana, "completadas": cantidad}
            for semana, cantidad in sorted(por_semana.items())
        ],
        "comparacion": {"actual": actual, "anterior": anterior},
        "historial_suficiente": len(eventos) >= 2
        and bool(any(evento.get("completado_en") for evento in eventos)),
        "notas": notas,
    }


def habit_analytics(dias: int = 30, today_factory=None) -> dict:
    hoy = today_factory() if today_factory else _hoy()
    inicio = hoy - timedelta(days=dias - 1)
    anterior_inicio = inicio - timedelta(days=dias)
    registros = habit_store.list_habits()

    habitos = []
    conteo_diario: Counter[date] = Counter()

    for registro in registros:
        completados = {
            date.fromisoformat(item["fecha"])
            for item in habit_store.completions(registro["id"])
        }
        actual = sum(1 for dia in completados if inicio <= dia <= hoy)
        anterior = sum(1 for dia in completados if anterior_inicio <= dia < inicio)
        heatmap = [
            {
                "fecha": dia.isoformat(),
                "nivel": 1 if dia in completados else 0,
            }
            for dia in cuenta_rango(inicio, dias)
        ]
        conteo_diario.update(dia for dia in completados if inicio <= dia <= hoy)

        habitos.append(
            {
                **registro,
                **habit_store.stats(registro["id"], hoy=hoy),
                "actual": actual,
                "anterior": anterior,
                "heatmap": heatmap,
            }
        )

    serie = [
        {"fecha": dia.isoformat(), "completados": conteo_diario[dia]}
        for dia in cuenta_rango(inicio, dias)
    ]
    mejor_dia = max(serie, key=lambda item: item["completados"], default=None)
    notas = []
    if not registros:
        notas.append("Aún no hay hábitos registrados.")
    elif not any(habito["actual"] for habito in habitos):
        notas.append("No hay cumplimientos registrados en el periodo seleccionado.")

    return {
        "periodo": {"inicio": inicio.isoformat(), "fin": hoy.isoformat(), "dias": dias},
        "habitos": habitos,
        "serie": serie,
        "mejor_dia": mejor_dia,
        "consistencia": (
            round(
                sum(habito["actual"] for habito in habitos)
                / (len(registros) * dias)
                * 100
            )
            if registros
            else 0
        ),
        "notas": notas,
    }


def cuenta_rango(inicio: date, dias: int) -> list[date]:
    return [inicio + timedelta(days=desplazamiento) for desplazamiento in range(dias)]


def finance_analytics(
    transacciones: list[dict],
    dias: int = 30,
    today_factory=None,
    fin: date | None = None,
) -> dict:
    hoy = fin or (today_factory() if today_factory else _hoy())
    inicio = hoy - timedelta(days=dias - 1)
    activas = [
        movimiento for movimiento in transacciones if not movimiento.get("archivado")
    ]

    en_periodo = [
        movimiento
        for movimiento in activas
        if (fecha := _date(movimiento.get("fecha"))) is not None
        and inicio <= fecha <= hoy
    ]

    ingresos = sum(
        movimiento.get("monto_centavos", 0)
        for movimiento in en_periodo
        if movimiento.get("tipo") == "ingreso"
    )
    gastos = sum(
        movimiento.get("monto_centavos", 0)
        for movimiento in en_periodo
        if movimiento.get("tipo") == "gasto"
    )
    neto = ingresos - gastos

    por_dia = []
    for dia in cuenta_rango(inicio, dias):
        ingresos_dia = sum(
            movimiento.get("monto_centavos", 0)
            for movimiento in en_periodo
            if movimiento.get("fecha") == dia.isoformat()
            and movimiento.get("tipo") == "ingreso"
        )
        gastos_dia = sum(
            movimiento.get("monto_centavos", 0)
            for movimiento in en_periodo
            if movimiento.get("fecha") == dia.isoformat()
            and movimiento.get("tipo") == "gasto"
        )
        por_dia.append(
            {
                "fecha": dia.isoformat(),
                "ingresos": round(ingresos_dia / 100, 2),
                "gastos": round(gastos_dia / 100, 2),
                "neto": round((ingresos_dia - gastos_dia) / 100, 2),
            }
        )

    por_categoria: dict[str, int] = {}
    for movimiento in en_periodo:
        if movimiento.get("tipo") != "gasto":
            continue
        categoria = movimiento.get("categoria") or "Otros"
        por_categoria[categoria] = por_categoria.get(categoria, 0) + movimiento.get(
            "monto_centavos", 0
        )

    recientes = sorted(
        activas,
        key=lambda movimiento: (
            movimiento.get("fecha") or "",
            movimiento.get("creado_en") or "",
        ),
        reverse=True,
    )[:8]

    pendientes = sum(
        1 for movimiento in activas if movimiento.get("sync_state") != "sincronizado"
    )
    notas = []
    if not en_periodo:
        notas.append("No hay movimientos registrados en el periodo seleccionado.")
    if pendientes:
        notas.append(
            f"Hay {pendientes} movimiento(s) pendiente(s) de sincronizar con Notion."
        )

    return {
        "periodo": {
            "inicio": inicio.isoformat(),
            "fin": hoy.isoformat(),
            "dias": dias,
        },
        "moneda": "MXN",
        "ingresos": round(ingresos / 100, 2),
        "gastos": round(gastos / 100, 2),
        "neto": round(neto / 100, 2),
        "tasa_ahorro": round(neto / ingresos * 100) if ingresos else 0,
        "movimientos": len(en_periodo),
        "por_dia": por_dia,
        "por_categoria": [
            {"categoria": categoria, "monto": round(valor / 100, 2)}
            for categoria, valor in sorted(
                por_categoria.items(), key=lambda item: item[1], reverse=True
            )
        ],
        "recientes": [
            {
                "id": movimiento.get("id", ""),
                "tipo": movimiento.get("tipo", ""),
                "concepto": movimiento.get("concepto", ""),
                "categoria": movimiento.get("categoria", ""),
                "monto": round(movimiento.get("monto_centavos", 0) / 100, 2),
                "fecha": movimiento.get("fecha", ""),
                "sync_state": movimiento.get("sync_state", ""),
            }
            for movimiento in recientes
        ],
        "pendientes_sync": pendientes,
        "notas": notas,
    }


def _centavos(movimiento: dict) -> int:
    return int(movimiento.get("monto_centavos") or 0)


def _pesos(centavos: int) -> float:
    return round(centavos / 100, 2)


def _agrupar(movimientos: list[dict], clave: str) -> dict[str, dict]:
    grupos: dict[str, dict] = {}
    for movimiento in movimientos:
        nombre = str(movimiento.get(clave) or "Otros")
        datos = grupos.setdefault(nombre, {"monto": 0, "movimientos": 0})
        datos["monto"] += _centavos(movimiento)
        datos["movimientos"] += 1
    return grupos


def _resumen_grupos(grupos: dict[str, dict], clave: str) -> list[dict]:
    ordenados = sorted(
        grupos.items(),
        key=lambda item: (item[1]["monto"], item[1]["movimientos"]),
        reverse=True,
    )
    return [
        {
            clave: nombre,
            "monto": _pesos(datos["monto"]),
            "movimientos": datos["movimientos"],
        }
        for nombre, datos in ordenados[:5]
    ]


def _movimiento_destacado(movimientos: list[dict]) -> dict | None:
    if not movimientos:
        return None
    movimiento = max(
        movimientos,
        key=lambda item: (_centavos(item), str(item.get("fecha") or "")),
    )
    return {
        "id": movimiento.get("id", ""),
        "tipo": movimiento.get("tipo", ""),
        "concepto": movimiento.get("concepto", ""),
        "categoria": movimiento.get("categoria", ""),
        "fecha": movimiento.get("fecha", ""),
        "monto": _pesos(_centavos(movimiento)),
    }


def finance_insights(
    transacciones: list[dict],
    dias: int = 30,
    today_factory=None,
    fin: date | None = None,
    tipo: str | None = None,
    categoria: str | None = None,
) -> dict:
    referencia = fin or (today_factory() if today_factory else _hoy())
    inicio = referencia - timedelta(days=max(1, dias) - 1)
    dias_reales = (referencia - inicio).days + 1
    activas = [item for item in transacciones if not item.get("archivado")]
    clave_categoria = (categoria or "").strip().casefold()
    en_periodo = []
    for item in activas:
        fecha = _date(item.get("fecha"))
        if fecha is None or not inicio <= fecha <= referencia:
            continue
        if tipo and item.get("tipo") != tipo:
            continue
        nombre = str(item.get("categoria") or "").strip().casefold()
        if clave_categoria and nombre != clave_categoria:
            continue
        en_periodo.append(item)

    gastos = [item for item in en_periodo if item.get("tipo") == "gasto"]
    ingresos = [item for item in en_periodo if item.get("tipo") == "ingreso"]

    gastos_dia = _resumen_grupos(_agrupar(gastos, "fecha"), "fecha")
    gastos_categoria = _resumen_grupos(_agrupar(gastos, "categoria"), "categoria")
    ingresos_dia = _resumen_grupos(_agrupar(ingresos, "fecha"), "fecha")

    total_gastos = sum(_centavos(item) for item in gastos)
    total_ingresos = sum(_centavos(item) for item in ingresos)
    notas = []
    if not en_periodo:
        notas.append("No hay movimientos registrados en el periodo indicado.")
    pendientes = sum(
        1 for item in en_periodo if item.get("sync_state") != "sincronizado"
    )
    if pendientes:
        notas.append(f"Hay {pendientes} movimiento(s) pendiente(s) de sincronizar.")

    return {
        "periodo": {
            "inicio": inicio.isoformat(),
            "fin": referencia.isoformat(),
            "dias": dias_reales,
        },
        "filtros": {"tipo": tipo or "", "categoria": categoria or ""},
        "resumen": {
            "movimientos": len(en_periodo),
            "gastos": _pesos(total_gastos),
            "ingresos": _pesos(total_ingresos),
            "neto": _pesos(total_ingresos - total_gastos),
            "gasto_promedio_diario": _pesos(round(total_gastos / dias_reales)),
        },
        "gastos": {
            "total": _pesos(total_gastos),
            "movimientos": len(gastos),
            "dia_mayor": gastos_dia[0] if gastos_dia else None,
            "categoria_mayor": gastos_categoria[0] if gastos_categoria else None,
            "movimiento_mayor": _movimiento_destacado(gastos),
            "top_dias": gastos_dia,
            "top_categorias": gastos_categoria,
        },
        "ingresos": {
            "total": _pesos(total_ingresos),
            "movimientos": len(ingresos),
            "dia_mayor": ingresos_dia[0] if ingresos_dia else None,
            "movimiento_mayor": _movimiento_destacado(ingresos),
            "top_dias": ingresos_dia,
        },
        "notas": notas,
    }


class AnalyticsService:
    """Resume tareas, hábitos y finanzas usando datos reales disponibles."""

    def __init__(
        self,
        agenda_service_factory,
        finance_service_factory=None,
    ) -> None:
        self._agenda_service_factory = agenda_service_factory
        self._finance_service_factory = finance_service_factory

    def task_summary(self, dias: int = 7) -> dict:
        tareas = self._agenda_service_factory().list_all()
        return task_analytics(tareas, dias)

    def habit_summary(self, dias: int = 30) -> dict:
        return habit_analytics(dias)

    def finance_summary(self, dias: int = 30) -> dict:
        if self._finance_service_factory is None:
            return finance_analytics([], dias)
        movimientos = self._finance_service_factory().listar()
        return finance_analytics(movimientos, dias)

    def dashboard_summary(self, dias: int = 30) -> dict:
        return {
            "periodo": {"dias": dias},
            "tareas": self.task_summary(7),
            "habitos": self.habit_summary(dias),
            "finanzas": self.finance_summary(dias),
        }
