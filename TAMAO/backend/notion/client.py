import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from backend.notion.config import (
    NOMBRE_AGENDA,
    NOMBRE_FINANZAS,
    NOMBRE_HABITOS,
    NOTION_DATABASES_URL,
    NOTION_PAGES_URL,
    NOTION_SEARCH_URL,
    NOTION_TIMEOUT,
    notion_headers,
)

TIME_ZONE = ZoneInfo("America/Mexico_City")


# BASE DE DATOS
def obtener_id_database(nombre: str) -> str:
    """
    Busca el ID de una base de datos de Notion por nombre.
    """

    data = {"query": nombre, "filter": {"value": "database", "property": "object"}}

    response = requests.post(
        NOTION_SEARCH_URL,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )

    response.raise_for_status()

    json_data = response.json()

    if not json_data.get("results"):
        return ""

    return json_data["results"][0]["id"]


def normalizar_fecha(fecha: str | None) -> str | None:
    """
    Agrega la zona horaria de Ciudad de México a una fecha
    que no tenga información de zona horaria.

    Ejemplo:

    2026-08-23T19:00:00
    ↓
    2026-08-23T19:00:00-06:00

    Si la fecha ya contiene una zona horaria, se conserva.
    """

    if not fecha:
        return fecha

    try:
        fecha_dt = datetime.fromisoformat(fecha)

        # Si es una fecha sin hora, la dejamos como fecha
        if fecha_dt.tzinfo is None and "T" not in fecha:
            return fecha

        # Si ya tiene zona horaria, no la modificamos
        if fecha_dt.tzinfo is not None:
            return fecha

        return fecha_dt.replace(tzinfo=TIME_ZONE).isoformat()

    except ValueError:
        raise ValueError(f"Formato de fecha inválido: {fecha}")


# CREAR TAREA
def crear_tarea(
    database_id: str,
    nombre: str,
    fecha_inicio: str = "",
    fecha_fin: str = "",
    estado: str = "Pendiente",
    tipo: str = "",
    area: str = "",
    descripcion: str = "",
) -> str:

    properties = {"Nombre": {"title": [{"text": {"content": nombre}}]}}

    # Fecha
    if fecha_inicio:
        fecha_inicio = normalizar_fecha(fecha_inicio)
        fecha_fin = normalizar_fecha(fecha_fin)

        fecha_data = {"start": fecha_inicio}

        if fecha_fin:
            fecha_data["end"] = fecha_fin

        properties["Fecha"] = {"date": fecha_data}

    # Estado
    if estado:
        properties["Estado"] = {"select": {"name": estado}}

    # Tipo
    if tipo:
        properties["Tipo"] = {"select": {"name": tipo}}

    # Área
    if area:
        properties["Área"] = {"select": {"name": area}}

    # Descripción
    if descripcion:
        properties["Descripción"] = {"rich_text": [{"text": {"content": descripcion}}]}

    data = {"parent": {"database_id": database_id}, "properties": properties}

    response = requests.post(
        NOTION_PAGES_URL,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )

    try:
        response.raise_for_status()
    except requests.HTTPError as error:
        raise requests.HTTPError(
            f"{error}; respuesta de Notion: {response.text}",
            response=response,
        ) from error

    result = response.json()

    if result.get("object") == "page":
        return f"Éxito: Tarea '{nombre}' creada correctamente en Notion."

    return f"Error al crear la tarea: {result}"


# BUSCAR TAREA
def buscar_tarea_por_nombre(database_id: str, nombre_tarea: str) -> str:

    url = f"https://api.notion.com/v1/databases/{database_id}/query"

    data = {"filter": {"property": "Nombre", "title": {"equals": nombre_tarea}}}

    response = requests.post(
        url,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )

    response.raise_for_status()

    json_data = response.json()

    results = json_data.get("results", [])

    if not results:
        return ""

    return results[0]["id"]


# ELIMINAR TAREA
def eliminar_tarea(page_id: str):

    url = f"{NOTION_PAGES_URL}/{page_id}"

    response = requests.patch(
        url,
        headers=notion_headers(),
        json={"archived": True},
        timeout=NOTION_TIMEOUT,
    )

    response.raise_for_status()

    return response.json()


def eliminar_tarea_por_nombre(database_id: str, nombre_tarea: str) -> str:

    page_id = buscar_tarea_por_nombre(database_id, nombre_tarea)

    if not page_id:
        return f"No se encontró ninguna tarea llamada '{nombre_tarea}'."

    respuesta = eliminar_tarea(page_id)

    if respuesta.get("archived") is True:
        return f"Tarea '{nombre_tarea}' eliminada con éxito."

    return f"Error al eliminar la tarea: {respuesta}"


# MODIFICAR TAREA
def modificar_tarea_por_nombre(
    database_id: str,
    nombre_tarea: str,
    nombre: str | None = None,
    fecha_inicio: str | None = None,
    fecha_fin: str | None = None,
    estado: str | None = None,
    tipo: str | None = None,
    area: str | None = None,
    descripcion: str | None = None,
) -> str:

    page_id = buscar_tarea_por_nombre(database_id, nombre_tarea)

    if not page_id:
        return f"No se encontró ninguna tarea llamada '{nombre_tarea}'."

    properties = {}

    # Nombre
    if nombre is not None:
        properties["Nombre"] = {"title": [{"text": {"content": nombre}}]}

    # Fecha
    if fecha_inicio is not None:
        fecha_inicio = normalizar_fecha(fecha_inicio)
        fecha_fin = normalizar_fecha(fecha_fin)

        fecha_data = {"start": fecha_inicio}

        if fecha_fin is not None:
            fecha_data["end"] = fecha_fin

        properties["Fecha"] = {"date": fecha_data}

    # Estado
    if estado is not None:
        properties["Estado"] = {"select": {"name": estado}}

    # Tipo
    if tipo is not None:
        properties["Tipo"] = {"select": {"name": tipo}}

    # Área
    if area is not None:
        properties["Área"] = {"select": {"name": area}}

    # Descripción
    if descripcion is not None:
        properties["Descripción"] = {"rich_text": [{"text": {"content": descripcion}}]}

    if not properties:
        return "No se indicó ninguna propiedad para modificar."

    data = {"properties": properties}

    url = f"{NOTION_PAGES_URL}/{page_id}"

    response = requests.patch(
        url,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )

    response.raise_for_status()

    result = response.json()

    if result.get("object") == "page":
        return f"Tarea '{nombre_tarea}' modificada correctamente."

    return f"Error al modificar la tarea: {result}"


def obtener_tarea_por_nombre(database_id: str, nombre_tarea: str) -> dict:
    """
    Busca una tarea por nombre y devuelve sus propiedades
    en un diccionario sencillo de interpretar.
    """

    page_id = buscar_tarea_por_nombre(database_id, nombre_tarea)

    if not page_id:
        return {"error": f"No se encontró ninguna tarea llamada '{nombre_tarea}'."}

    url = f"{NOTION_PAGES_URL}/{page_id}"

    response = requests.get(
        url,
        headers=notion_headers(),
        timeout=NOTION_TIMEOUT,
    )

    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as e:
        return {"error": f"Error al consultar la tarea en Notion: {e}"}

    return _convertir_pagina_a_tarea(response.json())


def _convertir_pagina_a_tarea(data: dict) -> dict:
    properties = data.get("properties", {})
    page_id = data.get("id", "")

    # NOMBRE
    nombre = ""

    nombre_data = properties.get("Nombre", {})

    title = nombre_data.get("title", [])

    if title:
        nombre = title[0].get("plain_text", "")

    # FECHA
    fecha_inicio = None
    fecha_fin = None

    fecha_data = properties.get("Fecha", {}).get("date")

    if fecha_data:
        fecha_inicio = fecha_data.get("start")
        fecha_fin = fecha_data.get("end")

    # ESTADO
    estado = None

    estado_data = properties.get("Estado", {}).get("select")

    if estado_data:
        estado = estado_data.get("name")

    # TIPO
    tipo = None

    tipo_data = properties.get("Tipo", {}).get("select")

    if tipo_data:
        tipo = tipo_data.get("name")

    # ÁREA
    area = None

    area_data = properties.get("Área", {}).get("select")

    if area_data:
        area = area_data.get("name")

    # DESCRIPCIÓN
    descripcion = ""

    descripcion_data = properties.get("Descripción", {}).get("rich_text", [])

    if descripcion_data:
        descripcion = "".join(item.get("plain_text", "") for item in descripcion_data)
    # DICCIONARIO FINAL
    tarea = {
        "id": page_id,
        "nombre": nombre,
        "fecha_inicio": fecha_inicio,
        "fecha_fin": fecha_fin,
        "estado": estado,
        "tipo": tipo,
        "area": area,
        "descripcion": descripcion,
    }
    return tarea


def obtener_tareas_semana(database_id: str) -> list[dict]:
    """
    Obtiene tareas fechadas desde hoy hasta siete días después, inclusive.
    """
    fecha_inicio = datetime.now(TIME_ZONE).date()
    fecha_fin = fecha_inicio + timedelta(days=7)

    return obtener_tareas_rango(
        database_id,
        fecha_inicio.isoformat(),
        fecha_fin.isoformat(),
    )


def obtener_tareas_rango(
    database_id: str,
    fecha_desde: str,
    fecha_hasta: str,
) -> list[dict]:
    """Obtiene tareas con fecha dentro de un rango inclusivo."""
    desde = date.fromisoformat(fecha_desde)
    hasta = date.fromisoformat(fecha_hasta)
    if desde > hasta:
        raise ValueError("fecha_desde debe ser anterior o igual a fecha_hasta.")

    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    data = {
        "filter": {
            "and": [
                {
                    "property": "Fecha",
                    "date": {"on_or_after": desde.isoformat()},
                },
                {
                    "property": "Fecha",
                    "date": {"on_or_before": hasta.isoformat()},
                },
            ]
        },
        "sorts": [
            {
                "property": "Fecha",
                "direction": "ascending",
            }
        ],
        "page_size": 100,
    }

    tareas = []

    while True:
        response = requests.post(
            url,
            headers=notion_headers(),
            json=data,
            timeout=NOTION_TIMEOUT,
        )
        response.raise_for_status()
        resultado = response.json()

        tareas.extend(
            _convertir_pagina_a_tarea(pagina) for pagina in resultado.get("results", [])
        )

        if not resultado.get("has_more"):
            return tareas

        next_cursor = resultado.get("next_cursor")
        if not next_cursor:
            raise RuntimeError(
                "Notion indicó que hay más tareas, "
                "pero no devolvió un cursor de paginación."
            )

        data["start_cursor"] = next_cursor


def obtener_tarea_por_id(page_id: str) -> dict:
    """Obtiene una tarea de Notion mediante su ID de página."""
    url = f"{NOTION_PAGES_URL}/{page_id}"

    response = requests.get(
        url,
        headers=notion_headers(),
        timeout=NOTION_TIMEOUT,
    )

    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as error:
        return {"error": f"Error al consultar la tarea en Notion: {error}"}

    return _convertir_pagina_a_tarea(response.json())


def modificar_tarea_por_id(
    page_id: str,
    nombre: str | None = None,
    fecha_inicio: str | None = None,
    fecha_fin: str | None = None,
    estado: str | None = None,
    tipo: str | None = None,
    area: str | None = None,
    descripcion: str | None = None,
) -> str:
    """Modifica una tarea identificada de forma inequívoca por su ID de página."""
    properties = {}

    if nombre is not None:
        properties["Nombre"] = {"title": [{"text": {"content": nombre}}]}

    if fecha_inicio is not None:
        fecha_inicio = normalizar_fecha(fecha_inicio)
        fecha_fin = normalizar_fecha(fecha_fin)

        fecha_data = {"start": fecha_inicio}
        if fecha_fin is not None:
            fecha_data["end"] = fecha_fin
        properties["Fecha"] = {"date": fecha_data}

    if estado is not None:
        properties["Estado"] = {"select": {"name": estado}}

    if tipo is not None:
        properties["Tipo"] = {"select": {"name": tipo}}

    if area is not None:
        properties["Área"] = {"select": {"name": area}}

    if descripcion is not None:
        properties["Descripción"] = {"rich_text": [{"text": {"content": descripcion}}]}

    if not properties:
        return "No se indicó ninguna propiedad para modificar."

    response = requests.patch(
        f"{NOTION_PAGES_URL}/{page_id}",
        headers=notion_headers(),
        json={"properties": properties},
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    result = response.json()

    if result.get("object") == "page":
        return f"Tarea '{page_id}' modificada correctamente."

    return f"Error al modificar la tarea: {result}"


def obtener_tareas_todas(database_id: str) -> list[dict]:
    """Obtiene todas las tareas de la base de datos, paginando cuando hace falta."""
    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    data: dict = {"page_size": 100}
    tareas: list[dict] = []

    while True:
        response = requests.post(
            url,
            headers=notion_headers(),
            json=data,
            timeout=NOTION_TIMEOUT,
        )
        response.raise_for_status()
        resultado = response.json()

        tareas.extend(
            _convertir_pagina_a_tarea(pagina) for pagina in resultado.get("results", [])
        )

        if not resultado.get("has_more"):
            return tareas

        next_cursor = resultado.get("next_cursor")
        if not next_cursor:
            raise RuntimeError(
                "Notion indicó que hay más tareas, "
                "pero no devolvió un cursor de paginación."
            )

        data["start_cursor"] = next_cursor


def obtener_tareas_pendientes(database_id: str) -> list[dict]:
    """Obtiene todas las tareas cuyo estado es Pendiente."""
    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    data = {
        "filter": {
            "property": "Estado",
            "select": {
                "equals": "Pendiente",
            },
        },
        "page_size": 100,
    }

    tareas = []

    while True:
        response = requests.post(
            url,
            headers=notion_headers(),
            json=data,
            timeout=NOTION_TIMEOUT,
        )
        response.raise_for_status()
        resultado = response.json()

        tareas.extend(
            _convertir_pagina_a_tarea(pagina) for pagina in resultado.get("results", [])
        )

        if not resultado.get("has_more"):
            return tareas

        next_cursor = resultado.get("next_cursor")
        if not next_cursor:
            raise RuntimeError(
                "Notion indicó que hay más tareas pendientes, "
                "pero no devolvió un cursor de paginación."
            )

        data["start_cursor"] = next_cursor


def _buscar_objeto(nombre: str, tipo: str) -> dict | None:
    data = {
        "query": nombre,
        "filter": {"value": tipo, "property": "object"},
    }
    response = requests.post(
        NOTION_SEARCH_URL,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    resultados = response.json().get("results", [])
    return resultados[0] if resultados else None


def _padre_para_finanzas() -> dict:
    padre_id = os.getenv("NOTION_PARENT_PAGE_ID")
    if padre_id:
        return {"type": "page_id", "page_id": padre_id}

    agenda = _buscar_objeto(NOMBRE_AGENDA, "database")
    if not agenda:
        raise RuntimeError(
            "No se pudo crear FINANZAS Lite: no se encontró AGENDA Lite "
            "para usar como referencia. Define NOTION_PARENT_PAGE_ID en .env."
        )

    padre = agenda.get("parent", {})
    if padre.get("type") == "page_id" and padre.get("page_id"):
        return {"type": "page_id", "page_id": padre["page_id"]}
    if padre.get("type") == "block_id" and padre.get("block_id"):
        return {"type": "block_id", "block_id": padre["block_id"]}

    raise RuntimeError(
        "No se pudo determinar la página padre de AGENDA Lite. "
        "Define NOTION_PARENT_PAGE_ID en .env."
    )


def _esquema_propiedades_finanzas() -> dict:
    return {
        "Concepto": {"title": {}},
        "ID local": {"rich_text": {}},
        "Tipo": {
            "select": {
                "options": [
                    {"name": "gasto", "color": "red"},
                    {"name": "ingreso", "color": "green"},
                ]
            }
        },
        "Monto": {"number": {"format": "number"}},
        "Moneda": {"select": {"options": [{"name": "MXN", "color": "blue"}]}},
        "Categoría": {"select": {}},
        "Descripción": {"rich_text": {}},
        "Fecha": {"date": {}},
    }


def _esquema_propiedades_habitos() -> dict:
    return {
        "Nombre": {"title": {}},
        "ID local": {"rich_text": {}},
        "Description": {"rich_text": {}},
        "Frecuencia": {"rich_text": {}},
        "Fecha creación": {"date": {}},
        "Archivado": {"checkbox": {}},
        "Cumplido hoy": {"checkbox": {}},
        "Último cumplimiento": {"date": {}},
    }


def _padre_para_habitos() -> dict:
    padre_id = os.getenv("NOTION_PARENT_PAGE_ID")
    if padre_id:
        return {"type": "page_id", "page_id": padre_id}

    agenda = _buscar_objeto(NOMBRE_AGENDA, "database")
    if not agenda:
        raise RuntimeError(
            f"No se pudo crear {NOMBRE_HABITOS}: no se encontró {NOMBRE_AGENDA}."
        )

    padre = agenda.get("parent", {})
    if padre.get("type") == "page_id" and padre.get("page_id"):
        return {"type": "page_id", "page_id": padre["page_id"]}
    if padre.get("type") == "block_id" and padre.get("block_id"):
        return {"type": "block_id", "block_id": padre["block_id"]}
    raise RuntimeError(
        f"No se pudo determinar la página padre de {NOMBRE_HABITOS}."
    )


def crear_database_habitos() -> str:
    data = {
        "parent": _padre_para_habitos(),
        "title": [{"type": "text", "text": {"content": NOMBRE_HABITOS}}],
        "properties": _esquema_propiedades_habitos(),
    }
    response = requests.post(
        NOTION_DATABASES_URL,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["id"]


def asegurar_database_habitos() -> str:
    existente = _buscar_objeto(NOMBRE_HABITOS, "database")
    if existente:
        actuales = existente.get("properties", {})
        faltantes = {
            nombre: esquema
            for nombre, esquema in _esquema_propiedades_habitos().items()
            if nombre not in actuales
        }
        if faltantes:
            response = requests.patch(
                f"{NOTION_DATABASES_URL}/{existente['id']}",
                headers=notion_headers(),
                json={"properties": faltantes},
                timeout=NOTION_TIMEOUT,
            )
            response.raise_for_status()
        return existente["id"]
    return crear_database_habitos()


def buscar_habito(database_id: str, habit_id: str) -> str:
    response = requests.post(
        f"{NOTION_DATABASES_URL}/{database_id}/query",
        headers=notion_headers(),
        json={
            "filter": {
                "property": "ID local",
                "rich_text": {"equals": habit_id},
            }
        },
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    resultados = response.json().get("results", [])
    return resultados[0]["id"] if resultados else ""


def crear_habito(database_id: str, habito: dict) -> str:
    existente = buscar_habito(database_id, habito["id"])
    if existente:
        return existente

    properties = {
        "Nombre": {"title": [{"text": {"content": habito["nombre"]}}]},
        "ID local": {"rich_text": [{"text": {"content": habito["id"]}}]},
        "Description": {
            "rich_text": [{"text": {"content": habito.get("descripcion") or ""}}]
        },
        "Frecuencia": {
            "rich_text": [{"text": {"content": habito.get("frecuencia") or "diaria"}}]
        },
        "Fecha creación": {"date": {"start": habito["fecha_creacion"][:10]}},
        "Archivado": {"checkbox": bool(habito.get("archivado"))},
        "Cumplido hoy": {"checkbox": False},
        "Último cumplimiento": {"date": None},
    }
    response = requests.post(
        NOTION_PAGES_URL,
        headers=notion_headers(),
        json={"parent": {"database_id": database_id}, "properties": properties},
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["id"]


def obtener_habitos(database_id: str) -> list[dict]:
    resultados = []
    cursor = None
    while True:
        data = {}
        if cursor:
            data["start_cursor"] = cursor
        response = requests.post(
            f"{NOTION_DATABASES_URL}/{database_id}/query",
            headers=notion_headers(),
            json=data,
            timeout=NOTION_TIMEOUT,
        )
        response.raise_for_status()
        pagina = response.json()
        resultados.extend(pagina.get("results", []))
        if not pagina.get("has_more"):
            return resultados
        cursor = pagina.get("next_cursor")


def _texto_propiedad(properties: dict, nombre: str) -> str:
    propiedad = properties.get(nombre, {})
    elementos = propiedad.get("title") or propiedad.get("rich_text") or []
    return "".join(
        elemento.get("plain_text")
        or elemento.get("text", {}).get("content", "")
        for elemento in elementos
    ).strip()


def _fecha_propiedad(properties: dict, nombre: str) -> str:
    return (properties.get(nombre, {}).get("date") or {}).get("start") or ""


def _booleano_propiedad(properties: dict, nombre: str) -> bool:
    return bool(properties.get(nombre, {}).get("checkbox"))


def serializar_habito_notion(pagina: dict) -> dict:
    properties = pagina.get("properties", {})
    return {
        "page_id": pagina["id"],
        "id": _texto_propiedad(properties, "ID local"),
        "nombre": _texto_propiedad(properties, "Nombre"),
        "descripcion": _texto_propiedad(properties, "Description"),
        "frecuencia": _texto_propiedad(properties, "Frecuencia") or "diaria",
        "fecha_creacion": _fecha_propiedad(properties, "Fecha creación"),
        "archivado": bool(pagina.get("archived"))
        or _booleano_propiedad(properties, "Archivado"),
        "cumplido_hoy": _booleano_propiedad(properties, "Cumplido hoy"),
        "ultimo_cumplimiento": _fecha_propiedad(properties, "Último cumplimiento"),
        "editado_en": pagina.get("last_edited_time", ""),
    }


def actualizar_id_local_habito(page_id: str, habit_id: str) -> None:
    response = requests.patch(
        f"{NOTION_PAGES_URL}/{page_id}",
        headers=notion_headers(),
        json={
            "properties": {
                "ID local": {"rich_text": [{"text": {"content": habit_id}}]}
            }
        },
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()


def archivar_habito(page_id: str) -> None:
    response = requests.patch(
        f"{NOTION_PAGES_URL}/{page_id}",
        headers=notion_headers(),
        json={"archived": True},
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()


def marcar_cumplido_hoy(page_id: str, marcado: bool) -> None:
    response = requests.patch(
        f"{NOTION_PAGES_URL}/{page_id}",
        headers=notion_headers(),
        json={
            "properties": {"Cumplido hoy": {"checkbox": marcado}}
        },
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()


def actualizar_ultimo_cumplimiento(page_id: str, fecha: str) -> None:
    response = requests.patch(
        f"{NOTION_PAGES_URL}/{page_id}",
        headers=notion_headers(),
        json={
            "properties": {
                "Último cumplimiento": {"date": {"start": fecha}}
            }
        },
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()


def crear_database_finanzas() -> str:
    data = {
        "parent": _padre_para_finanzas(),
        "title": [{"type": "text", "text": {"content": NOMBRE_FINANZAS}}],
        "properties": _esquema_propiedades_finanzas(),
    }
    response = requests.post(
        NOTION_DATABASES_URL,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["id"]


def asegurar_database_finanzas() -> str:
    existente = _buscar_objeto(NOMBRE_FINANZAS, "database")
    if existente:
        actuales = existente.get("properties", {})
        faltantes = {
            nombre: esquema
            for nombre, esquema in _esquema_propiedades_finanzas().items()
            if nombre not in actuales
        }
        if faltantes:
            respuesta = requests.patch(
                f"{NOTION_DATABASES_URL}/{existente['id']}",
                headers=notion_headers(),
                json={"properties": faltantes},
                timeout=NOTION_TIMEOUT,
            )
            respuesta.raise_for_status()
        return existente["id"]
    return crear_database_finanzas()


def buscar_movimiento_financiero(database_id: str, transaction_id: str) -> str:
    url = f"{NOTION_DATABASES_URL}/{database_id}/query"
    cursor = None
    while True:
        data = {
            "filter": {
                "property": "ID local",
                "rich_text": {"equals": transaction_id},
            }
        }
        if cursor:
            data["start_cursor"] = cursor
        response = requests.post(
            url,
            headers=notion_headers(),
            json=data,
            timeout=NOTION_TIMEOUT,
        )
        response.raise_for_status()
        cuerpo = response.json()
        resultados = cuerpo.get("results", [])
        if resultados:
            return resultados[0]["id"]
        if not cuerpo.get("has_more"):
            return ""
        cursor = cuerpo.get("next_cursor")
        if not cursor:
            return ""


def _propiedades_movimiento(movimiento: dict) -> dict:
    return {
        "Concepto": {"title": [{"text": {"content": movimiento["concepto"]}}]},
        "ID local": {"rich_text": [{"text": {"content": movimiento["id"]}}]},
        "Tipo": {"select": {"name": movimiento["tipo"]}},
        "Monto": {"number": movimiento["monto_centavos"] / 100},
        "Moneda": {"select": {"name": movimiento.get("moneda") or "MXN"}},
        "Categoría": {"select": {"name": movimiento.get("categoria") or "Otros"}},
        "Descripción": {
            "rich_text": [{"text": {"content": movimiento.get("descripcion") or ""}}]
        },
        "Fecha": {"date": {"start": movimiento["fecha"]}},
    }


def crear_movimiento_financiero(database_id: str, movimiento: dict) -> str:
    existente = buscar_movimiento_financiero(database_id, movimiento["id"])
    if existente:
        return existente

    data = {
        "parent": {"database_id": database_id},
        "properties": _propiedades_movimiento(movimiento),
    }
    response = requests.post(
        NOTION_PAGES_URL,
        headers=notion_headers(),
        json=data,
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["id"]


def actualizar_movimiento_financiero(page_id: str, movimiento: dict) -> str:
    response = requests.patch(
        f"{NOTION_PAGES_URL}/{page_id}",
        headers=notion_headers(),
        json={"properties": _propiedades_movimiento(movimiento)},
        timeout=NOTION_TIMEOUT,
    )
    response.raise_for_status()
    return page_id


def archivar_movimiento_financiero(page_id: str) -> None:
    eliminar_tarea(page_id)
