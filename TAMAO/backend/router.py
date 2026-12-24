from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

router = APIRouter(prefix="/tamao", tags=["TAMAO"])

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
FRONTEND_FILE = (
    Path(__file__).resolve().parent.parent / "frontend" / "simple" / "index.html"
)


class TAMAOQuery(BaseModel):
    prompt: str
    model: Literal["qwen3.5:2b", "qwen3.5:4b"] = "qwen3.5:4b"


@router.get("/simple", response_class=HTMLResponse)
def tamao_app():
    if not FRONTEND_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="No se encontró TAMAO/frontend/simple/index.html",
        )
    return FRONTEND_FILE.read_text(encoding="utf-8")


@router.get("/status")
def tamao_status():
    return {
        "module": "TAMAO",
        "status": "ready",
        "ollama_target": OLLAMA_URL,
    }


@router.post("/ask")
async def tamao_ask(query: TAMAOQuery):
    payload = {
        "model": query.model,
        "prompt": query.prompt,
        "stream": False,
        "think": False,
    }
    timeout = httpx.Timeout(connect=10.0, read=180.0, write=30.0, pool=10.0)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.post(OLLAMA_URL, json=payload)
            res.raise_for_status()
            data = res.json()
            return {
                "module": "TAMAO",
                "model": query.model,
                "response": data.get("response", ""),
            }
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error hablando con Ollama desde TAMAO ({type(exc).__name__}): {exc!r}",  # noqa: E501
        ) from exc
