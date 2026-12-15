import os
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router
from backend.notion.client import obtener_id_database
from backend.notion.config import NOMBRE_AGENDA
from backend.notion.repository import NotionAgendaRepository
from backend.repositories.agenda import AgendaRepository
from backend.services.agenda import AgendaService
from backend.services.agent import AgentService
from backend.services.analytics import AnalyticsService
from backend.services.finance import FinanceService
from backend.services.habits import HabitService
from backend.storage.database import initialize


@lru_cache(maxsize=1)
def _database_id() -> str:
    database_id = obtener_id_database(NOMBRE_AGENDA)
    if not database_id:
        raise RuntimeError(
            f"No se encontró la base de datos '{NOMBRE_AGENDA}' en Notion."
        )
    return database_id


def _agenda_factory() -> AgendaRepository:
    return NotionAgendaRepository(_database_id(), NOMBRE_AGENDA)


@lru_cache(maxsize=1)
def _agenda_service() -> AgendaService:
    return AgendaService(_agenda_factory)


@lru_cache(maxsize=1)
def _finance_service() -> FinanceService:
    return FinanceService()


@lru_cache(maxsize=1)
def _analytics_service() -> AnalyticsService:
    return AnalyticsService(_agenda_service, _finance_service)


@lru_cache(maxsize=1)
def _habit_service() -> HabitService:
    return HabitService()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_services(app)
    yield


def configure_services(app: FastAPI) -> None:
    initialize()
    app.state.agent_service = AgentService(
        _agenda_factory,
        finance_factory=_finance_service,
    )
    app.state.agenda_service = _agenda_service()
    app.state.analytics_service = _analytics_service()
    app.state.finance_service = _finance_service()
    app.state.habit_service = _habit_service()


def create_app() -> FastAPI:
    application = FastAPI(
        title="Life OS API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(router)

    frontend_dist = os.getenv("LIFEOS_FRONTEND_DIST")
    if frontend_dist and Path(frontend_dist).is_dir():
        application.mount(
            "/",
            StaticFiles(directory=frontend_dist, html=True),
            name="frontend",
        )
    return application


app = create_app()
