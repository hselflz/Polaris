# POLARIS

POLARIS es una API FastAPI que centraliza el acceso a Ollama y sirve el módulo
LifeOS desde un único proceso. Está pensado para ejecutarse de forma permanente
en el servidor local POLARIS (Ubuntu Server), aunque también puede ejecutarse en
desarrollo desde Windows.

## Cómo funciona

`main.py` crea la aplicación FastAPI, expone `/health` y `/chat`, y monta LifeOS
como módulo bajo `/life-os`. El servicio de systemd inicia Uvicorn en el puerto
8000 y reinicia la aplicación si se detiene.

LifeOS conserva su estructura propia dentro de `Life_OS/`: backend, frontend
React, almacenamiento SQLite, integración con Notion, CLI, escritorio y pruebas.
Su API completa está disponible bajo `/life-os/api/v1` y su interfaz web compilada
en `/life-os/app/`. La interfaz sencilla original se conserva en `/life-os/simple`.

Las consultas de IA se envían al Ollama que corre en el mismo servidor:
`http://127.0.0.1:11434`. Los modelos publicados son `qwen3.5:2b` y
`qwen3.5:4b`; el modelo rápido predeterminado es `qwen3.5:2b` y las consultas
usan `think=false`. Los mensajes cortos usan un camino rápido sin cargar todas
las herramientas de LifeOS. Las operaciones de agenda, hábitos y finanzas usan
el agente completo y sus herramientas.

## Ejecución local

Desde la carpeta del proyecto:

```powershell
uv sync
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

La API local queda en `http://127.0.0.1:8000`.

Para preparar el frontend React de LifeOS:

```powershell
cd Life_OS/frontend
npm ci
npm run build
cd ../..
```

## Despliegue en POLARIS

El proyecto se copia a `/home/polaris/polaris-app`. En el servidor se ejecuta:

```bash
cd ~/polaris-app
uv sync --locked
sudo systemctl restart polaris-api
```

La interfaz queda disponible en:

```text
http://192.168.3.45:8000/life-os/app/
```

Comprobaciones básicas:

```bash
curl -f http://127.0.0.1:8000/health
curl -f http://127.0.0.1:8000/life-os/api/v1/health
curl -f http://127.0.0.1:8000/life-os/api/v1/models
sudo systemctl status polaris-api --no-pager
```

Las credenciales y tokens se guardan en `Life_OS/.env` y no deben añadirse a
Git. La base de datos local y los logs también están excluidos por `.gitignore`.

## Pruebas y calidad

La prueba remota crea una sesión real, consulta Qwen, mide el tiempo de respuesta
y elimina la sesión al terminar:

```powershell
uv run python tests/test_polaris_lifeos.py --model qwen3.5:2b
```

Para instalar y activar los hooks de pre-commit:

```powershell
uv sync --extra dev
uv run pre-commit install
uv run pre-commit run --all-files
```
