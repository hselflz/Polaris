import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

TAMAO_ROOT = Path(__file__).resolve().parent / "TAMAO"
sys.path.insert(0, str(TAMAO_ROOT))

from backend.api.main import configure_services as configure_tamao_services
from backend.api.routes import router as tamao_api_router

from TAMAO.backend.router import router as tamao_router

TAMAO_FRONTEND_DIST = TAMAO_ROOT / "frontend" / "dist"
TAMAO_SIMPLE_FRONTEND = TAMAO_ROOT / "frontend" / "simple" / "index.html"


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    configure_tamao_services(application)
    yield


app = FastAPI(title="POLARIS API", lifespan=lifespan)
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(tamao_router)
app.include_router(tamao_api_router, prefix="/tamao")


@app.get("/tamao/app", include_in_schema=False)
def tamao_app_redirect():
    return RedirectResponse(url="/tamao/app/", status_code=307)


@app.get("/tamao/app/", include_in_schema=False)
def tamao_app():
    index_file = TAMAO_FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return FileResponse(TAMAO_SIMPLE_FRONTEND)


TAMAO_ASSETS = TAMAO_FRONTEND_DIST / "assets"
if TAMAO_ASSETS.is_dir():
    app.mount(
        "/tamao/app/assets",
        StaticFiles(directory=TAMAO_ASSETS),
        name="tamao-assets",
    )


class ChatRequest(BaseModel):
    prompt: str
    model: Literal["qwen3.5:2b", "qwen3.5:4b"] = "qwen3.5:4b"


@app.get("/health")
def health():
    return {"status": "ok", "target_server": "192.168.3.45", "modules": ["TAMAO"]}


@app.post("/chat")
async def chat(req: ChatRequest):
    payload = {
        "model": req.model,
        "prompt": req.prompt,
        "stream": False,
        "think": False,
    }
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            res = await client.post(OLLAMA_URL, json=payload)
            res.raise_for_status()
            data = res.json()
            return {"model": req.model, "response": data.get("response", "")}
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error hablando con Ollama en POLARIS: {exc}",
        ) from exc
