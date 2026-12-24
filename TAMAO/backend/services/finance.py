import re
import sqlite3
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from backend.notion.finance import NotionFinanceSync
from backend.services.analytics import finance_analytics, finance_insights
from backend.storage import finance as finance_store

TIME_ZONE = ZoneInfo("America/Mexico_City")
TIPOS = ("gasto", "ingreso")

CATEGORIAS = {
    "gasto": {
        "Comida": (
            "comida",
            "desayuno",
            "almuerzo",
            "cena",
            "restaurante",
            "cafe",
            "café",
            "mercado",
            "super",
            "supermercado",
        ),
        "Transporte": (
            "transporte",
            "gasolina",
            "taxi",
            "uber",
            "didi",
            "camion",
            "autobus",
            "metro",
            "estacionamiento",
        ),
        "Hogar": (
            "hogar",
            "renta",
            "luz",
            "agua",
            "internet",
            "telefono",
            "teléfono",
            "limpieza",
            "mueble",
        ),
        "Entretenimiento": (
            "entretenimiento",
            "cine",
            "netflix",
            "spotify",
            "juego",
            "concierto",
            "viaje",
            "vacacion",
        ),
        "Salud": (
            "salud",
            "medico",
            "médico",
            "farmacia",
            "medicina",
            "dentista",
            "gimnasio",
        ),
        "Educación": (
            "educacion",
            "educación",
            "libro",
            "curso",
            "universidad",
            "escuela",
            "colegiatura",
        ),
    },
    "ingreso": {
        "Sueldo": ("sueldo", "nomina", "nómina", "salario", "pago"),
        "Freelance": ("freelance", "proyecto", "cliente", "honorario"),
    },
}


def _hoy() -> date:
    return datetime.now(TIME_ZONE).date()


def parsear_monto(valor) -> int:
    if isinstance(valor, bool):
        raise ValueError("El monto debe ser un número positivo.")

    texto = str(valor).strip().lower()
    multiplicador = 1
    if re.search(r"\b\d+(?:[.,]\d+)?\s*k\b", texto):
        multiplicador = 1000

    texto = re.sub(r"\b(?:mxn|pesos?|dollars?|usd)\b", "", texto)
    texto = re.sub(r"\s+", "", texto)
    texto = texto.replace("$", "")
    texto = re.sub(r"[^\d.,-]", "", texto)

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        if re.search(r",\d{1,2}$", texto):
            texto = texto.replace(",", ".")
        else:
            texto = texto.replace(",", "")

    try:
        monto = Decimal(texto) * multiplicador
    except InvalidOperation as error:
        raise ValueError("No pude entender el monto.") from error

    if monto <= 0:
        raise ValueError("El monto debe ser mayor a cero.")

    return int((monto * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def categoria_sugerida(tipo: str, concepto: str) -> str:
    texto = concepto.casefold()
    for categoria, palabras in CATEGORIAS.get(tipo, {}).items():
        if any(palabra in texto for palabra in palabras):
            return categoria
    return "Otros"


class FinanceService:
    """Registra movimientos en SQLite y los replica en Notion."""

    def __init__(self, syncer=None) -> None:
        self._syncer = syncer if syncer is not None else NotionFinanceSync()

    def _sincronizar(self, movimiento: dict) -> str:
        try:
            page_id = self._syncer.sincronizar(movimiento)
        except Exception as error:  # noqa: BLE001
            mensaje = getattr(error, "message", None) or str(error)
            finance_store.mark_sync_error(movimiento["id"], mensaje)
            return f"pendiente de sincronizar: {mensaje}"
        finance_store.mark_synced(movimiento["id"], page_id)
        return "sincronizado con Notion"

    @staticmethod
    def _resultado(movimiento: dict, estado: str) -> dict:
        actualizado = finance_store.get_transaction(movimiento["id"])
        return {"movimiento": actualizado or movimiento, "sync": estado}

    @staticmethod
    def _validar_fecha(fecha: str | None) -> str:
        if not fecha:
            return _hoy().isoformat()
        try:
            return date.fromisoformat(str(fecha)).isoformat()
        except ValueError as error:
            raise ValueError("La fecha debe tener formato YYYY-MM-DD.") from error

    def registrar(
        self,
        tipo: str,
        monto,
        concepto: str,
        fecha: str | None = None,
        categoria: str | None = None,
        descripcion: str = "",
        fingerprint: str | None = None,
        origen: str = "manual",
        banco: str = "",
        cuenta: str = "",
        referencia: str = "",
        importado_en: str | None = None,
    ) -> dict:
        tipo_normalizado = str(tipo).strip().casefold()
        if tipo_normalizado not in TIPOS:
            raise ValueError("El tipo debe ser 'gasto' o 'ingreso'.")

        nombre = str(concepto).strip()
        if not nombre:
            raise ValueError("Falta el concepto del movimiento.")

        movimiento = finance_store.create_transaction(
            tipo=tipo_normalizado,
            monto_centavos=parsear_monto(monto),
            moneda="MXN",
            categoria=(categoria or "").strip()
            or categoria_sugerida(
                tipo_normalizado,
                nombre,
            ),
            concepto=nombre,
            descripcion=descripcion,
            fecha=self._validar_fecha(fecha),
            fingerprint=fingerprint,
            origen=origen,
            banco=banco,
            cuenta=cuenta,
            referencia=referencia,
            importado_en=importado_en,
        )
        estado = self._sincronizar(movimiento)
        return self._resultado(movimiento, estado)

    def listar(self, **filtros) -> list[dict]:
        return finance_store.list_transactions(**filtros)

    def obtener(self, transaction_id: str) -> dict | None:
        return finance_store.get_transaction(transaction_id)

    def analizar_importacion(self, texto, nombre_archivo: str = "") -> dict:
        from backend.services.importador_financiero import analizar_csv

        resultado = analizar_csv(texto, nombre_archivo)
        vistos: dict[str, dict] = {}
        for fila in resultado["movimientos"]:
            estado, duplicado, motivo = self._estado_duplicado(fila, vistos)
            fila["estado"] = estado
            fila["duplicado_de"] = (
                duplicado.get("id") or f"fila {duplicado.get('indice')}"
                if duplicado
                else None
            )
            fila["motivo"] = motivo
            fila["seleccionado"] = estado in {"nuevo", "posible_duplicado"}
            huella = fila.get("fingerprint")
            if huella and huella not in vistos:
                vistos[huella] = fila
        resultado["resumen"] = {
            "nuevos": sum(
                1 for fila in resultado["movimientos"] if fila["estado"] == "nuevo"
            ),
            "duplicados": sum(
                1
                for fila in resultado["movimientos"]
                if fila["estado"].startswith("duplicado")
            ),
            "posibles": sum(
                1
                for fila in resultado["movimientos"]
                if fila["estado"] == "posible_duplicado"
            ),
            "errores": len(resultado["errores"]),
        }
        return resultado

    def _estado_duplicado(
        self,
        fila: dict,
        vistos: dict[str, dict],
    ) -> tuple[str, dict | None, str]:
        from backend.services.importador_financiero import (
            conceptos_similares,
            huella_fallback,
        )

        existente = None
        if fila.get("referencia"):
            existente = finance_store.find_by_reference(
                fila.get("banco", ""),
                fila.get("cuenta", ""),
                fila["referencia"],
            )
        if existente is None and fila.get("fingerprint"):
            existente = finance_store.find_by_fingerprint(fila["fingerprint"])
        if existente is None:
            alterna = huella_fallback(
                fila["fecha"],
                fila["tipo"],
                fila["monto_centavos"],
                fila.get("concepto_clave") or "",
            )
            existente = finance_store.find_by_fingerprint(alterna)
        if existente is not None:
            sufijo = " (archivado)" if existente.get("archivado") else ""
            return (
                "duplicado",
                existente,
                f"Ya registrado{sufijo}: {existente['concepto']}",
            )

        if fila.get("fingerprint") in vistos:
            anterior = vistos[fila["fingerprint"]]
            return (
                "duplicado_interno",
                anterior,
                f"Repetido dentro del CSV en la fila {anterior['indice']}.",
            )

        desde = (date.fromisoformat(fila["fecha"]) - timedelta(days=3)).isoformat()
        hasta = (date.fromisoformat(fila["fecha"]) + timedelta(days=3)).isoformat()
        candidatos = finance_store.list_transactions(
            tipo=fila["tipo"],
            fecha_desde=desde,
            fecha_hasta=hasta,
        )
        for candidato in candidatos:
            if candidato["monto_centavos"] != fila["monto_centavos"]:
                continue
            if conceptos_similares(fila["concepto"], candidato["concepto"]):
                motivo = (
                    f"Posible duplicado de {candidato['fecha']}: "
                    f"{candidato['concepto']}"
                )
                return "posible_duplicado", candidato, motivo
        return "nuevo", None, fila.get("motivo", "")

    def importar_filas(self, filas: list[dict]) -> dict:
        from backend.services.importador_financiero import (
            BANCO_SANTANDER,
            CUENTA_SANTANDER,
            ORIGEN_SANTANDER,
            huella_movimiento,
        )

        creados = []
        omitidos = []
        errores = []
        for fila in filas:
            indice = fila.get("indice")
            try:
                tipo = str(fila.get("tipo") or "").strip().casefold()
                if tipo not in TIPOS:
                    raise ValueError("El tipo debe ser 'gasto' o 'ingreso'.")
                concepto = str(fila.get("concepto") or "").strip()
                if not concepto:
                    raise ValueError("Falta el concepto del movimiento.")
                monto_centavos = int(fila.get("monto_centavos") or 0)
                if monto_centavos <= 0:
                    raise ValueError("El monto debe ser mayor a cero.")
                fecha = self._validar_fecha(fila.get("fecha"))
                banco = str(fila.get("banco") or BANCO_SANTANDER)
                cuenta = str(fila.get("cuenta") or CUENTA_SANTANDER)
                referencia = str(fila.get("referencia") or "").strip()
                categoria = str(fila.get("categoria") or "").strip() or (
                    categoria_sugerida(tipo, concepto)
                )
                normalizada = {
                    **fila,
                    "fecha": fecha,
                    "tipo": tipo,
                    "concepto": concepto,
                    "banco": banco,
                    "cuenta": cuenta,
                    "referencia": referencia,
                    "monto_centavos": monto_centavos,
                }
                fingerprint = huella_movimiento(normalizada)
                existente = None
                if referencia:
                    existente = finance_store.find_by_reference(
                        banco, cuenta, referencia
                    )
                if existente is None and fingerprint:
                    existente = finance_store.find_by_fingerprint(fingerprint)
                if existente is not None:
                    omitidos.append(
                        {
                            "indice": indice,
                            "motivo": f"Ya registrado: {existente['concepto']}",
                        }
                    )
                    continue

                descripcion = str(fila.get("descripcion") or "").strip()
                if referencia:
                    descripcion = f"{descripcion} · Ref. {referencia}".strip(" ·")
                resultado = self.registrar(
                    tipo=tipo,
                    monto=f"{monto_centavos / 100:.2f}",
                    concepto=concepto,
                    fecha=fecha,
                    categoria=categoria,
                    descripcion=descripcion,
                    fingerprint=fingerprint,
                    origen=ORIGEN_SANTANDER,
                    banco=banco,
                    cuenta=cuenta,
                    referencia=referencia,
                )
                creados.append({"indice": indice, **resultado})
            except sqlite3.IntegrityError:
                omitidos.append({"indice": indice, "motivo": "Ya registrado."})
            except (TypeError, ValueError) as error:
                errores.append({"indice": indice, "motivo": str(error)})
        return {"creados": creados, "omitidos": omitidos, "errores": errores}

    def corregir(self, transaction_id: str, cambios: dict) -> dict:
        datos = dict(cambios)
        if "monto" in datos:
            datos["monto_centavos"] = parsear_monto(datos.pop("monto"))
        if "tipo" in datos:
            datos["tipo"] = str(datos["tipo"]).strip().casefold()
            if datos["tipo"] not in TIPOS:
                raise ValueError("El tipo debe ser 'gasto' o 'ingreso'.")
        if "fecha" in datos:
            datos["fecha"] = self._validar_fecha(datos["fecha"])
        if "concepto" in datos:
            datos["concepto"] = str(datos["concepto"]).strip()
            if not datos["concepto"]:
                raise ValueError("El concepto no puede estar vacío.")
        if "categoria" in datos:
            datos["categoria"] = str(datos["categoria"]).strip() or "Otros"

        actual = finance_store.get_transaction(transaction_id)
        if (
            actual
            and actual.get("origen") != "manual"
            and any(
                clave in datos
                for clave in ("tipo", "monto_centavos", "concepto", "fecha")
            )
        ):
            from backend.services.importador_financiero import huella_movimiento

            datos["fingerprint"] = huella_movimiento({**actual, **datos})

        permitidos = {
            "tipo",
            "monto_centavos",
            "categoria",
            "concepto",
            "descripcion",
            "fecha",
            "fingerprint",
        }
        datos = {clave: valor for clave, valor in datos.items() if clave in permitidos}

        movimiento = finance_store.update_transaction(transaction_id, **datos)
        if movimiento is None:
            raise LookupError("No se encontró el movimiento.")

        estado = self._sincronizar(movimiento)
        return self._resultado(movimiento, estado)

    def eliminar(self, transaction_id: str) -> dict:
        movimiento = finance_store.archive_transaction(transaction_id)
        if movimiento is None:
            raise LookupError("No se encontró el movimiento.")

        estado = self._sincronizar(movimiento)
        return self._resultado(movimiento, estado)

    def reenviar_pendientes(self) -> list[dict]:
        resultados = []
        for movimiento in finance_store.pending_sync():
            resultados.append(
                {
                    "id": movimiento["id"],
                    "concepto": movimiento["concepto"],
                    "sync": self._sincronizar(movimiento),
                }
            )
        return resultados

    def _movimientos_filtrados(
        self,
        *,
        tipo: str,
        categoria: str,
        fecha_desde: str,
        fecha_hasta: str,
    ) -> list[dict]:
        return self.listar(
            tipo=tipo or None,
            categoria=categoria or None,
            fecha_desde=fecha_desde or None,
            fecha_hasta=fecha_hasta or None,
        )

    def resumen(
        self,
        dias: int = 30,
        *,
        tipo: str = "",
        categoria: str = "",
        fecha_desde: str = "",
        fecha_hasta: str = "",
        fin: date | None = None,
    ) -> dict:
        movimientos = self._movimientos_filtrados(
            tipo=tipo,
            categoria=categoria,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
        )
        return finance_analytics(movimientos, dias, fin=fin)

    def analizar(
        self,
        dias: int = 30,
        *,
        tipo: str = "",
        categoria: str = "",
        fecha_desde: str = "",
        fecha_hasta: str = "",
        fin: date | None = None,
    ) -> dict:
        movimientos = self._movimientos_filtrados(
            tipo=tipo,
            categoria=categoria,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
        )
        return finance_insights(
            movimientos,
            dias,
            fin=fin,
            tipo=tipo or None,
            categoria=categoria or None,
        )
