# LifeOS dentro de POLARIS

LifeOS conserva su backend, frontend React, CLI, aplicación de escritorio y pruebas.
En POLARIS, la interfaz React se publica en `/life-os/app/` y la API en
`/life-os/api/v1/`. La interfaz sencilla original sigue disponible en
`/life-os/simple`.

LifeOS usa Ollama en `http://127.0.0.1:11434` y expone los modelos disponibles en
POLARIS: `qwen3.5:4b` y `qwen3.5:2b`. Las solicitudes de chat desactivan el modo de
razonamiento con `think=false`. El contexto de Ollama se configura a 16,384
tokens y el historial se recorta a 16 mensajes para dejar espacio al prompt y
las herramientas de LifeOS. El modelo se mantiene cargado 30 minutos después
de la última consulta para evitar recargas lentas.

## Frontend para POLARIS y modo local

Desde `Life_OS/frontend`, instala dependencias y genera el sitio estático:

```bash
npm ci
npm run build
```

El frontend usa rutas de assets relativas para funcionar tanto bajo `/life-os/app/`
en POLARIS como en el servidor local de LifeOS.
Durante `npm run dev`, la interfaz apunta por defecto a la API de POLARIS en
`http://192.168.3.45:8000/life-os/api/v1`; el parámetro `?api=` permite cambiar
el destino cuando se necesite probar el servidor local de LifeOS.

## Configuración

Las variables sensibles (por ejemplo `NOTION_TOKEN`) se leen desde `Life_OS/.env`.
No se incluye el archivo `.env.example` en producción: úsalo como referencia. El
almacenamiento local se guarda por defecto en la carpeta de datos del usuario; se
puede cambiar con `LIFEOS_DATA_DIR` o indicar un archivo SQLite concreto con
`LIFEOS_DB_PATH`.
