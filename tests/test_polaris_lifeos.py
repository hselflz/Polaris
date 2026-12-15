"""Prueba una petición real contra LifeOS desplegado en POLARIS.

Uso desde la terminal de VS Code:
    python scripts/test_polaris_lifeos.py
    python scripts/test_polaris_lifeos.py --base-url http://100.x.x.x:8000
    python scripts/test_polaris_lifeos.py --keep-session
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

import httpx


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default="http://192.168.3.45:8000",
        help="URL base de POLARIS (por ejemplo, la IP de Tailscale).",
    )
    parser.add_argument("--model", default="qwen3.5:2b")
    parser.add_argument(
        "--prompt",
        default="Responde exactamente: POLARIS responde.",
    )
    parser.add_argument(
        "--keep-session",
        action="store_true",
        help="No borrar la sesión creada por la prueba.",
    )
    return parser.parse_args()


def show(label: str, value: Any) -> None:
    print(f"\n{label}")
    if isinstance(value, (dict, list)):
        print(json.dumps(value, ensure_ascii=False, indent=2))
    else:
        print(value)


def main() -> int:
    args = parse_args()
    base_url = args.base_url.rstrip("/")
    api_url = f"{base_url}/life-os/api/v1"
    session_id: str | None = None

    print(f"Conectando a {base_url}")
    try:
        with httpx.Client(timeout=httpx.Timeout(180.0, connect=10.0)) as client:
            response = client.get(f"{base_url}/health")
            response.raise_for_status()
            show("/health", response.json())

            response = client.get(f"{api_url}/health")
            response.raise_for_status()
            show("LifeOS /health", response.json())

            response = client.get(f"{api_url}/models")
            response.raise_for_status()
            models = response.json()
            show("Modelos publicados", models)

            started = time.perf_counter()
            response = client.post(
                f"{api_url}/sessions",
                json={"provider": "ollama", "model": args.model},
            )
            response.raise_for_status()
            session_id = response.json()["id"]
            print(f"\nSesión creada: {session_id}")

            print(f"Pregunta: {args.prompt}")
            response = client.post(
                f"{api_url}/sessions/{session_id}/messages",
                json={"message": args.prompt},
            )
            elapsed = time.perf_counter() - started
            response.raise_for_status()
            result = response.json()
            show(f"Respuesta ({elapsed:.2f} s)", result)

            if not args.keep_session:
                cleanup = client.delete(f"{api_url}/sessions/{session_id}")
                cleanup.raise_for_status()
                print("\nSesión de prueba eliminada.")

    except httpx.HTTPStatusError as error:
        print(
            f"\nERROR HTTP {error.response.status_code} en {error.request.url}: "
            f"{error.response.text}",
            file=sys.stderr,
        )
        return 1
    except httpx.HTTPError as error:
        print(f"\nERROR de conexión: {error}", file=sys.stderr)
        return 1
    except (KeyError, ValueError) as error:
        print(f"\nERROR de respuesta inesperada: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
