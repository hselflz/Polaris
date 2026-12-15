from datetime import date
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status  # type: ignore
from pydantic import BaseModel, Field

from backend.core.config import MODELOS_DISPONIBLES, PROVEEDORES
from backend.providers.base import ProviderConfig
from backend.services.agenda import AgendaService
from backend.services.agent import (
    AgentService,
    SessionNotFoundError,
    SessionSnapshot,
    SessionSummary,
)
from backend.services.analytics import AnalyticsService
from backend.services.finance import FinanceService
from backend.services.habits import HabitService

router = APIRouter(prefix="/api/v1")


class ModelRequest(BaseModel):
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)


class CreateSessionRequest(ModelRequest):
    pass


class MessageRequest(BaseModel):
    message: str = Field(min_length=1)


class AgendaTask(BaseModel):
    id: str = ""
    nombre: str
    fecha_inicio: str | None = None
    fecha_fin: str | None = None
    estado: str | None = None
    tipo: str | None = None
    area: str | None = None
    descripcion: str = ""


class CreateTaskRequest(BaseModel):
    nombre: str = Field(min_length=1)
    fecha_inicio: str = ""
    fecha_fin: str = ""
    estado: str = "Pendiente"
    tipo: str = ""
    area: str = ""
    descripcion: str = ""


class TaskCreationResult(BaseModel):
    message: str


class TaskMutationResult(BaseModel):
    message: str
    task: AgendaTask


class MoveTaskRequest(BaseModel):
    fecha: str = Field(min_length=10, max_length=10)


class HabitRequest(BaseModel):
    nombre: str = Field(min_length=1)
    descripcion: str = ""
    frecuencia: str = "diaria"


class HabitUpdateRequest(BaseModel):
    nombre: str | None = None
    descripcion: str | None = None
    frecuencia: str | None = None


class CompletionRequest(BaseModel):
    fecha: str = Field(min_length=10, max_length=10)
    completado: bool = True


class CreateFinanceRequest(BaseModel):
    tipo: str = Field(min_length=1)
    monto: str | float
    concepto: str = Field(min_length=1)
    fecha: str = ""
    categoria: str = ""
    descripcion: str = ""


class UpdateFinanceRequest(BaseModel):
    tipo: str | None = None
    monto: str | float | None = None
    concepto: str | None = None
    fecha: str | None = None
    categoria: str | None = None
    descripcion: str | None = None


class AnalyzeFinanceImportRequest(BaseModel):
    texto: str = Field(min_length=1)
    nombre_archivo: str = ""


class FinanceImportRowRequest(BaseModel):
    indice: int | None = None
    fecha: str = Field(min_length=10)
    tipo: str = Field(min_length=1)
    monto_centavos: int = Field(gt=0)
    concepto: str = Field(min_length=1)
    categoria: str = ""
    descripcion: str = ""
    referencia: str = ""
    banco: str = ""
    cuenta: str = ""


class ImportFinanceRequest(BaseModel):
    filas: list[FinanceImportRowRequest] = Field(min_length=1)


def get_agent_service(request: Request) -> AgentService:
    return request.app.state.agent_service


def get_agenda_service(request: Request) -> AgendaService:
    return request.app.state.agenda_service


def get_analytics_service(request: Request) -> AnalyticsService:
    return request.app.state.analytics_service


def get_habit_service(request: Request) -> HabitService:
    return request.app.state.habit_service


def get_finance_service(request: Request) -> FinanceService:
    return request.app.state.finance_service


def _provider_config(provider: str, model: str) -> ProviderConfig:
    if provider not in PROVEEDORES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Proveedor no disponible: {provider}",
        )

    normalized_model = model.strip()
    if not normalized_model:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El modelo no puede estar vacío.",
        )
    if not any(
        item["provider"] == provider and item["model"] == normalized_model
        for item in MODELOS_DISPONIBLES
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Modelo no disponible en POLARIS: {normalized_model}",
        )
    return ProviderConfig(provider=provider, model=normalized_model)


def _raise_session_not_found(error: SessionNotFoundError) -> NoReturn:
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=str(error),
    ) from error


def _validar_filtros_financieros(
    tipo: str | None,
    fecha_desde: str | None,
    fecha_hasta: str | None,
) -> None:
    if tipo is not None and tipo not in {"gasto", "ingreso"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El tipo debe ser 'gasto' o 'ingreso'.",
        )
    for nombre, valor in (("fecha_desde", fecha_desde), ("fecha_hasta", fecha_hasta)):
        if not valor:
            continue
        try:
            date.fromisoformat(valor)
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{nombre} no tiene un formato válido.",
            ) from error
    if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="fecha_desde no puede ser posterior a fecha_hasta.",
        )


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/models")
def list_models(
    service: AgentService = Depends(get_agent_service),
) -> list[dict[str, str]]:
    return service.list_models()


@router.get("/agenda/today", response_model=list[AgendaTask])
def agenda_today(
    service: AgendaService = Depends(get_agenda_service),
) -> list[dict]:
    try:
        return service.list_today()
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/agenda/week", response_model=list[AgendaTask])
def agenda_week(
    service: AgendaService = Depends(get_agenda_service),
) -> list[dict]:
    try:
        return service.list_week()
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.post("/agenda/tasks", response_model=TaskCreationResult)
def create_task(
    payload: CreateTaskRequest,
    service: AgendaService = Depends(get_agenda_service),
) -> dict[str, str]:
    nombre = payload.nombre.strip()
    if not nombre:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El nombre de la tarea no puede estar vacío.",
        )

    datos = {
        "nombre": nombre,
        "fecha_inicio": payload.fecha_inicio.strip(),
        "fecha_fin": payload.fecha_fin.strip(),
        "estado": payload.estado.strip(),
        "tipo": payload.tipo.strip(),
        "area": payload.area.strip(),
        "descripcion": payload.descripcion.strip(),
    }

    try:
        message = service.create_task(**datos)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    if message.casefold().startswith(("error", "no se encontró")):
        raise HTTPException(status_code=502, detail=message)

    return {"message": message}


@router.get("/agenda/all", response_model=list[AgendaTask])
def agenda_all(
    service: AgendaService = Depends(get_agenda_service),
) -> list[dict]:
    try:
        return service.list_all()
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.post("/agenda/tasks/{task_id}/complete", response_model=TaskMutationResult)
def complete_task(
    task_id: str,
    service: AgendaService = Depends(get_agenda_service),
) -> dict:
    try:
        message, task = service.complete_task(task_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"message": message, "task": task}


@router.post("/agenda/tasks/{task_id}/move", response_model=TaskMutationResult)
def move_task(
    task_id: str,
    payload: MoveTaskRequest,
    service: AgendaService = Depends(get_agenda_service),
) -> dict:
    try:
        date.fromisoformat(payload.fecha)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha no tiene un formato válido.",
        ) from error

    try:
        message, task = service.move_task(task_id, payload.fecha)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"message": message, "task": task}


@router.get("/agenda/summary")
def agenda_summary(
    service: AgendaService = Depends(get_agenda_service),
) -> dict:
    try:
        return service.weekly_summary()
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/habits")
def list_habits(
    service: HabitService = Depends(get_habit_service),
) -> list[dict]:
    return service.list_habits()


@router.post("/habits", status_code=status.HTTP_201_CREATED)
def create_habit(
    payload: HabitRequest,
    service: HabitService = Depends(get_habit_service),
) -> dict:
    nombre = payload.nombre.strip()
    if not nombre:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El nombre del hábito no puede estar vacío.",
        )
    return service.create_habit(
        nombre=nombre,
        descripcion=payload.descripcion.strip(),
        frecuencia=payload.frecuencia.strip() or "diaria",
    )


@router.patch("/habits/{habit_id}")
def update_habit(
    habit_id: str,
    payload: HabitUpdateRequest,
    service: HabitService = Depends(get_habit_service),
) -> dict:
    cambios = payload.model_dump(exclude_none=True)
    habito = service.update_habit(habit_id, **cambios)
    if habito is None:
        raise HTTPException(status_code=404, detail="No existe ese hábito.")
    return habito


@router.delete("/habits/{habit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit(
    habit_id: str,
    service: HabitService = Depends(get_habit_service),
) -> None:
    if not service.delete_habit(habit_id):
        raise HTTPException(status_code=404, detail="No existe ese hábito.")


@router.post("/habits/{habit_id}/completion")
def set_habit_completion(
    habit_id: str,
    payload: CompletionRequest,
    service: HabitService = Depends(get_habit_service),
) -> dict:
    try:
        date.fromisoformat(payload.fecha)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha no tiene un formato válido.",
        ) from error
    return service.set_completion(habit_id, payload.fecha, payload.completado)


@router.get("/analytics/tasks")
def task_analytics_endpoint(
    dias: int = Query(default=7, ge=1, le=365),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict:
    try:
        return service.task_summary(dias)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/analytics/habits")
def habit_analytics_endpoint(
    dias: int = Query(default=30, ge=1, le=365),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict:
    return service.habit_summary(dias)


@router.post("/finance/imports/analyze")
def analyze_finance_import(
    payload: AnalyzeFinanceImportRequest,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    try:
        return service.analizar_importacion(payload.texto, payload.nombre_archivo)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.post("/finance/imports")
def import_finance_transactions(
    payload: ImportFinanceRequest,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    try:
        filas = [fila.model_dump() for fila in payload.filas]
        return service.importar_filas(filas)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/finance/transactions")
def finance_transactions(
    tipo: str | None = Query(default=None),
    categoria: str | None = Query(default=None),
    fecha_desde: str | None = Query(default=None),
    fecha_hasta: str | None = Query(default=None),
    limite: int = Query(default=50, ge=1, le=500),
    service: FinanceService = Depends(get_finance_service),
) -> list[dict]:
    _validar_filtros_financieros(tipo, fecha_desde, fecha_hasta)
    return service.listar(
        tipo=tipo,
        categoria=categoria,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        limite=limite,
    )


@router.get("/finance/transactions/{transaction_id}")
def get_finance_transaction(
    transaction_id: str,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    movimiento = service.obtener(transaction_id)
    if movimiento is None:
        raise HTTPException(status_code=404, detail="No existe ese movimiento.")
    return movimiento


@router.post("/finance/transactions", status_code=status.HTTP_201_CREATED)
def create_finance_transaction(
    payload: CreateFinanceRequest,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    datos = payload.model_dump()
    try:
        return service.registrar(**datos)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.patch("/finance/transactions/{transaction_id}")
def update_finance_transaction(
    transaction_id: str,
    payload: UpdateFinanceRequest,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    cambios = payload.model_dump(exclude_none=True)
    if not cambios:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No indicaste ningún cambio.",
        )
    try:
        return service.corregir(transaction_id, cambios)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.delete("/finance/transactions/{transaction_id}")
def delete_finance_transaction(
    transaction_id: str,
    service: FinanceService = Depends(get_finance_service),
) -> dict:
    try:
        return service.eliminar(transaction_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.post("/finance/sync/retry")
def retry_finance_sync(
    service: FinanceService = Depends(get_finance_service),
) -> list[dict]:
    try:
        return service.reenviar_pendientes()
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/analytics/finance")
def finance_analytics_endpoint(
    dias: int = Query(default=30, ge=1, le=365),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict:
    try:
        return service.finance_summary(dias)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/dashboard/summary")
def dashboard_summary_endpoint(
    dias: int = Query(default=30, ge=1, le=365),
    service: AnalyticsService = Depends(get_analytics_service),
) -> dict:
    try:
        return service.dashboard_summary(dias)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.get("/sessions")
def list_sessions(
    service: AgentService = Depends(get_agent_service),
) -> list[SessionSummary]:
    return service.list_sessions()


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(
    payload: CreateSessionRequest | None = None,
    service: AgentService = Depends(get_agent_service),
) -> dict[str, str]:
    selected = payload or CreateSessionRequest(
        provider=MODELOS_DISPONIBLES[0]["provider"],
        model=MODELOS_DISPONIBLES[0]["model"],
    )
    config = _provider_config(selected.provider, selected.model)
    try:
        session_id = service.create_session(config)
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"id": session_id, "provider": config.provider, "model": config.model}


@router.get("/sessions/{session_id}")
def get_session(
    session_id: str,
    service: AgentService = Depends(get_agent_service),
) -> SessionSnapshot:
    try:
        return service.get_session_snapshot(session_id)
    except SessionNotFoundError as error:
        _raise_session_not_found(error)


@router.post("/sessions/{session_id}/messages")
def send_message(
    session_id: str,
    payload: MessageRequest,
    service: AgentService = Depends(get_agent_service),
) -> dict[str, str]:
    message = payload.message.strip()
    if not message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El mensaje no puede estar vacío.",
        )
    try:
        response = service.send_message(session_id, message)
    except SessionNotFoundError as error:
        _raise_session_not_found(error)
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"role": "assistant", "content": response}


@router.post("/sessions/{session_id}/model")
def switch_model(
    session_id: str,
    payload: ModelRequest,
    service: AgentService = Depends(get_agent_service),
) -> dict[str, str]:
    config = _provider_config(payload.provider, payload.model)
    try:
        service.switch_model(session_id, config)
    except SessionNotFoundError as error:
        _raise_session_not_found(error)
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"provider": config.provider, "model": config.model}


@router.post(
    "/sessions/{session_id}/reset",
    status_code=status.HTTP_204_NO_CONTENT,
)
def reset_session(
    session_id: str,
    service: AgentService = Depends(get_agent_service),
) -> None:
    try:
        service.reset_session(session_id)
    except SessionNotFoundError as error:
        _raise_session_not_found(error)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_session(
    session_id: str,
    service: AgentService = Depends(get_agent_service),
) -> None:
    try:
        service.delete_session(session_id)
    except SessionNotFoundError as error:
        _raise_session_not_found(error)
