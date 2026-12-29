from collections.abc import Callable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.repositories.agenda import AgendaRepository
from backend.services.analytics import task_analytics
from backend.storage import tasks as task_store

TIME_ZONE = ZoneInfo("America/Mexico_City")


def _hoy() -> date:
    return datetime.now(TIME_ZONE).date()


class AgendaService:
    """Expone la agenda para las vistas de Hoy, Semana y Capturar."""

    def __init__(
        self,
        agenda_factory: Callable[[], AgendaRepository],
        *,
        today_factory: Callable[[], date] | None = None,
    ) -> None:
        self._agenda_factory = agenda_factory
        self._repository: AgendaRepository | None = None
        self._today_factory = today_factory or _hoy

    def _repo(self) -> AgendaRepository:
        if self._repository is None:
            self._repository = self._agenda_factory()
        return self._repository

    @staticmethod
    def _start_date(tarea: dict) -> date | None:
        value = tarea.get("fecha_inicio")
        if not value:
            return None
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return None

    @staticmethod
    def _end_date(tarea: dict, inicio: date) -> date:
        value = tarea.get("fecha_fin")
        if not value:
            return inicio
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return inicio

    @staticmethod
    def _sort_key(tarea: dict) -> tuple[bool, str, str]:
        return (
            not bool(tarea.get("fecha_inicio")),
            str(tarea.get("fecha_inicio") or ""),
            str(tarea.get("nombre") or ""),
        )

    def list_today(self) -> list[dict]:
        hoy = self._today_factory()
        resultado = []

        for tarea in self._repo().obtener_tareas_semana():
            inicio = self._start_date(tarea)
            if inicio is None:
                continue
            fin = self._end_date(tarea, inicio)
            if inicio <= hoy <= fin:
                resultado.append(tarea)

        return sorted(resultado, key=self._sort_key)

    def list_week(self) -> list[dict]:
        hoy = self._today_factory()
        limite = hoy + timedelta(days=7)
        resultado = []

        # Usamos la consulta completa, que también alimenta /agenda/all, y
        # filtramos localmente para evitar que un filtro remoto de Notion por
        # la propiedad Fecha rompa el resumen semanal.
        for tarea in self.list_all():
            inicio = self._start_date(tarea)
            if inicio is not None and hoy <= inicio < limite:
                resultado.append(tarea)

        return sorted(resultado, key=self._sort_key)

    def create_task(self, **datos) -> str:
        return self._repo().crear_tarea(**datos)

    def list_all(self) -> list[dict]:
        repositorio = self._repo()
        obtener_todas = getattr(repositorio, "obtener_tareas_todas", None)
        if obtener_todas:
            tareas = obtener_todas()
        else:
            tareas = []
            vistas = [
                repositorio.obtener_tareas_semana(),
                repositorio.obtener_tareas_pendientes(),
            ]
            for grupo in vistas:
                for tarea in grupo:
                    clave = str(tarea.get("id") or tarea.get("nombre") or "")
                    if not any(
                        str(vista.get("id") or vista.get("nombre") or "") == clave
                        for vista in tareas
                    ):
                        tareas.append(tarea)

        task_store.observe(tareas)
        return sorted(tareas, key=self._sort_key)

    def _buscar_tarea(self, task_id: str) -> dict:
        for tarea in self.list_all():
            if str(tarea.get("id") or "") == task_id:
                return tarea
        raise LookupError("No se encontró la tarea en Notion.")

    @staticmethod
    def _cambiar_dia(valor: str | None, dia: date) -> str:
        if not valor:
            return ""
        texto = str(valor)
        if "T" not in texto:
            return dia.isoformat()
        try:
            momento = datetime.fromisoformat(texto)
        except ValueError:
            return dia.isoformat()
        return datetime.combine(dia, momento.timetz()).isoformat(timespec="seconds")

    def complete_task(self, task_id: str) -> tuple[str, dict]:
        tarea = self._buscar_tarea(task_id)
        mensaje = self._repo().modificar_tarea_por_id(task_id, estado="Completado")
        if self._es_error(mensaje):
            raise RuntimeError(mensaje)
        actualizada = {**tarea, "estado": "Completado"}
        task_store.observe([actualizada])
        return mensaje, actualizada

    def move_task(self, task_id: str, fecha: str) -> tuple[str, dict]:
        try:
            dia = date.fromisoformat(fecha)
        except ValueError as error:
            raise ValueError("La fecha no tiene un formato válido.") from error

        tarea = self._buscar_tarea(task_id)
        inicio = self._cambiar_dia(tarea.get("fecha_inicio"), dia)

        fin_original = tarea.get("fecha_fin")
        fin = ""
        if fin_original:
            inicio_original = self._start_date(tarea)
            fin_fecha = self._end_date(tarea, inicio_original or dia)
            desplazamiento = (fin_fecha - (inicio_original or dia)).days
            fin = self._cambiar_dia(fin_original, dia + timedelta(days=desplazamiento))

        cambios = {"fecha_inicio": inicio}
        if fin_original:
            cambios["fecha_fin"] = fin

        mensaje = self._repo().modificar_tarea_por_id(task_id, **cambios)
        if self._es_error(mensaje):
            raise RuntimeError(mensaje)

        actualizada = {**tarea, "fecha_inicio": inicio, "fecha_fin": fin}
        task_store.observe([actualizada])
        return mensaje, actualizada

    def weekly_summary(self) -> dict:
        tareas = self.list_week()
        resumen = task_analytics(
            tareas,
            7,
            self._today_factory,
            inicio_factory=self._today_factory,
        )
        return {
            "inicio": resumen["periodo"]["inicio"],
            "fin": resumen["periodo"]["fin"],
            "programadas": resumen["programadas"],
            "completadas": resumen["completadas"],
            "pendientes": resumen["pendientes"],
            "vencidas": resumen["vencidas"],
            "porcentaje": resumen["porcentaje"],
            "por_dia": resumen["por_dia"],
            "notas": resumen["notas"],
            "historial_suficiente": resumen["historial_suficiente"],
        }

    @staticmethod
    def _es_error(mensaje: str) -> bool:
        return mensaje.casefold().startswith(("error", "no se encontró"))
