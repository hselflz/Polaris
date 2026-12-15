### Servidor POLARIS

- Ubuntu Server 24.04.3 LTS.
- IP local: `192.168.3.45`.
- Proyecto desplegado en:

```text
/home/polaris/polaris-app
```

- Servicio `polaris-api` configurado en systemd.
- Arranca automáticamente y se reinicia si falla.
- FastAPI escucha en:

```text
0.0.0.0:8000
```

### API principal

Endpoints disponibles:

```text
GET  /health
POST /chat
```

Ejemplo:

```text
http://192.168.3.45:8000/health
```

### LifeOS integrado

LifeOS completo está dentro de:

```text
Polaris/Life_OS
```

Incluye:

- Agenda.
- Tareas.
- Hábitos.
- Finanzas.
- Analítica.
- Sesiones de conversación.
- Integración con Notion.
- Base de datos SQLite local.
- Frontend React.
- CLI.
- Aplicación de escritorio original.
- Pruebas internas.

La interfaz web principal está publicada en:

```text
http://192.168.3.45:8000/life-os/app/
```

La API completa de LifeOS está en:

```text
http://192.168.3.45:8000/life-os/api/v1/
```

Ejemplos:

```text
/life-os/api/v1/health
/life-os/api/v1/models
/life-os/api/v1/sessions
/life-os/api/v1/agenda/...
/life-os/api/v1/habits
/life-os/api/v1/finance/...
```

La interfaz sencilla original se conserva en:

```text
/life-os/simple
```

### Modelos de IA

LifeOS utiliza únicamente Ollama en POLARIS:

```text
http://127.0.0.1:11434
```

Modelos disponibles:

```text
qwen3.5:2b
qwen3.5:4b
```

El modelo rápido predeterminado es:

```text
qwen3.5:2b
```

Las consultas usan:

```json
"think": false
```

El modelo se mantiene cargado durante aproximadamente 30 minutos después de una consulta. Lo confirmaste con:

```text
UNTIL 29 minutes from now
```

### Optimización actual

Se añadió un modo rápido para mensajes cortos como:

```text
hola
Responde exactamente: POLARIS responde.
```

Ese modo:

- No carga todo el prompt de LifeOS.
- No envía todas las herramientas.
- Usa un contexto pequeño.
- Responde aproximadamente en unos segundos cuando el modelo está caliente.

Las acciones reales de agenda, finanzas y hábitos siguen usando el flujo completo con herramientas, por lo que pueden tardar más.

### Prueba desde Visual Studio Code

Existe este script:

```text
Polaris/tests/test_polaris_lifeos.py
```

Se ejecuta con:

```powershell
.\.venv\Scripts\python.exe tests\test_polaris_lifeos.py --model qwen3.5:2b
```

El test comprueba:

1. Salud de POLARIS.
2. Salud de LifeOS.
3. Modelos publicados.
4. Creación de sesión.
5. Petición real a Qwen.
6. Tiempo de respuesta.
7. Eliminación de la sesión de prueba.

La prueba ya respondió correctamente:

```text
Respuesta (5.43 s)
"content": "POLARIS responde."
```

### Persistencia y configuración

- El `.env` de LifeOS está en:

```text
/home/polaris/polaris-app/Life_OS/.env
```

- Contiene la configuración de Notion y las integraciones.
- La base SQLite se guarda localmente en el servidor.
- La configuración de Ollama incluye:
  - `OLLAMA_HOST`
  - `OLLAMA_KEEP_ALIVE`
  - `OLLAMA_NUM_CTX`
  - `MAX_HISTORY_MESSAGES`

### Acceso remoto pendiente

Desde la red local funciona con:

```text
http://192.168.3.45:8000/life-os/app/
```

Para usarlo desde el celular fuera de casa, la opción recomendada es instalar Tailscale en POLARIS y en el teléfono. Todavía no está configurado.

### Estado actual

La parte principal ya está construida y funcionando:

- API activa.
- LifeOS integrado.
- Frontend publicado.
- Qwen funcionando desde POLARIS.
- Modo rápido añadido.
- Modelo mantenido en memoria.
- Prueba remota funcionando.
- Servicio persistente con systemd.