# POLARIS

POLARIS es la capa principal que mantiene activa la API de FastAPI y conecta sus
módulos con el servicio local de Ollama. Su función es actuar como un punto de
entrada único para la interfaz web, las consultas de IA y el módulo TAMAO.

TAMAO (Time, Attention, Momentum, Alignment, Organization) es el nombre oficial
del espacio personal de gestión de tiempo, atención, impulso, alineación y
organización.

## Arquitectura

El proceso principal está en `main.py`. Allí se crea la aplicación FastAPI, se
registran los middleware y se montan las rutas generales y las de TAMAO.

TAMAO vive dentro de `TAMAO/` como un módulo integrado. Conserva sus propios
servicios de agenda, hábitos, finanzas, analítica, sesiones, almacenamiento
SQLite, integración con Notion, frontend React, CLI y aplicación de escritorio.

POLARIS expone el módulo completo bajo `/tamao`, mientras mantiene disponible
la interfaz sencilla original como una ruta secundaria.

## Flujo de una consulta

1. El frontend envía la petición a la API de POLARIS.
2. FastAPI identifica si corresponde a una ruta general o a una operación de
   TAMAO.
3. Las consultas breves pasan por un camino rápido con un contexto reducido.
4. Las operaciones de agenda, hábitos y finanzas activan el agente completo y
   sus herramientas.
5. El proveedor Ollama envía la conversación al modelo seleccionado.
6. El resultado vuelve al frontend y, cuando corresponde, se actualiza SQLite,
   Notion o ambos.

## Inteligencia artificial

Los modelos se ejecutan en el Ollama local del servidor. TAMAO publica los
modelos `qwen3.5:2b` y `qwen3.5:4b`, con `qwen3.5:2b` como opción rápida.

Las consultas usan `think=false` para reducir el tiempo de respuesta en CPU. El
modelo se mantiene cargado durante un periodo prolongado después de cada uso,
evitando recargas innecesarias entre consultas consecutivas.

El agente completo conserva un historial limitado y usa un contexto amplio para
acomodar el prompt de TAMAO y las definiciones de herramientas. Las consultas
rápidas no cargan ese prompt ni todas las herramientas.

## Persistencia e integraciones

- SQLite conserva sesiones, tareas, hábitos y movimientos financieros locales.
- Notion sirve como integración externa para agenda y finanzas.
- Las credenciales se leen desde `TAMAO/.env` y no forman parte del código.
- Las bases de datos, logs, entornos virtuales y builds generados quedan fuera
  del control de versiones.

## Ejecución continua

En el servidor, systemd mantiene activo el proceso Uvicorn de POLARIS. El servicio
se inicia con el sistema y se reinicia automáticamente si la API se detiene.

El frontend compilado de TAMAO se sirve desde la misma aplicación FastAPI, por
lo que la interfaz y la API comparten el mismo origen.
