import csv
import hashlib
import io
import re
import unicodedata
from datetime import date, timedelta

from backend.services.finance import categoria_sugerida, parsear_monto

BANCO_SANTANDER = "Santander"
CUENTA_SANTANDER = "**2195"
ORIGEN_SANTANDER = "santander_csv"
CABECERA_SANTANDER = [
    "FECHA",
    "HORA",
    "SUCURSAL",
    "CONCEPTO",
    "RETIRO",
    "DEPOSITO",
    "SALDO",
    "REFERENCIA",
]
MESES = {
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
}
REGLAS_CATEGORIA = {
    "gasto": (
        (("autob", "metrotap"), "Transporte"),
        (("metrobus",), "Transporte"),
        (("autob",), "Transporte"),
        (("taxi",), "Transporte"),
        (("uber",), "Transporte"),
        (("didi",), "Transporte"),
        (("carls", "jr"), "Comida"),
        (("oxxo",), "Comida"),
        (("supercenter",), "Comida"),
        (("mercadopago",), "Comida"),
        (("mercado", "pago"), "Comida"),
        (("clip", "mx"), "Comida"),
        (("oasis",), "Comida"),
        (("colgate",), "Hogar"),
        (("palmol",), "Hogar"),
    ),
    "ingreso": (
        (("sueldo",), "Sueldo"),
        (("nomina",), "Sueldo"),
        (("salario",), "Sueldo"),
        (("freelance",), "Freelance"),
        (("cliente",), "Freelance"),
        (("honorario",), "Freelance"),
    ),
}


def decodificar(texto: bytes | str) -> str:
    if isinstance(texto, str):
        return texto.lstrip("\ufeff")
    for codificacion in ("utf-8-sig", "latin-1"):
        try:
            return texto.decode(codificacion)
        except UnicodeDecodeError:
            continue
    return texto.decode("latin-1", errors="replace")


def clave_texto(valor: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", str(valor))
    sin_acentos = "".join(
        caracter for caracter in descompuesto if not unicodedata.combining(caracter)
    )
    return re.sub(r"[^a-z0-9]+", " ", sin_acentos.casefold()).strip()


def limpiar_concepto(valor: str) -> str:
    texto = re.sub(r"\s+", " ", str(valor)).strip()
    texto = re.sub(r"\s+\d{5,}$", "", texto).strip()
    contraparte = extraer_contraparte(texto)
    if contraparte:
        return f"Transferencia a {titular(contraparte)}"
    return titular(texto)


def titular(valor: str) -> str:
    return " ".join(
        palabra.capitalize() if palabra[:1].isalpha() else palabra
        for palabra in str(valor).split()
    )


def extraer_contraparte(valor: str) -> str | None:
    coincidencia = re.search(
        r"^transferencia(?:\s+interbancaria)?\s+a\s+(.+)$",
        str(valor).strip(),
        flags=re.IGNORECASE,
    )
    if not coincidencia:
        return None
    return coincidencia.group(1).strip(" .:-")


def parsear_fecha_santander(valor: str) -> str:
    texto = str(valor).strip()
    coincidencia = re.match(r"^(\d{1,2})/([A-Za-zÁÉÍÓÚáéíóú]{3,})/(\d{4})$", texto)
    if coincidencia:
        dia, mes_texto, anio = coincidencia.groups()
        mes = MESES.get(clave_texto(mes_texto)[:3])
        if mes is None:
            raise ValueError(f"Mes desconocido: {mes_texto}")
        return date(int(anio), mes, int(dia)).isoformat()
    return date.fromisoformat(texto).isoformat()


def monto_desde_columna(valor: str) -> int:
    texto = str(valor or "").strip()
    if not texto or texto == "-":
        raise ValueError("La celda de monto está vacía.")
    texto = re.sub(r"[$\s]", "", texto)
    texto = re.sub(r"^-", "", texto)
    if not texto:
        raise ValueError("La celda de monto está vacía.")
    return parsear_monto(texto)


def categoria_santander(tipo: str, concepto: str) -> str:
    clave = clave_texto(concepto)
    for palabras, categoria in REGLAS_CATEGORIA.get(tipo, ()):
        if all(palabra in clave for palabra in palabras):
            return categoria
    return categoria_sugerida(tipo, clave)


def huella_referencia(banco: str, cuenta: str, referencia: str) -> str:
    base = f"{banco}|{cuenta}|{referencia}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def huella_fallback(
    fecha: str,
    tipo: str,
    monto_centavos: int,
    concepto_clave: str,
) -> str:
    base = f"{fecha}|{tipo}|{monto_centavos}|{concepto_clave}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def huella_movimiento(fila: dict) -> str:
    referencia = str(fila.get("referencia") or "").strip()
    if referencia:
        return huella_referencia(
            str(fila.get("banco") or BANCO_SANTANDER),
            str(fila.get("cuenta") or CUENTA_SANTANDER),
            referencia,
        )
    return huella_fallback(
        str(fila.get("fecha") or ""),
        str(fila.get("tipo") or ""),
        int(fila.get("monto_centavos") or 0),
        clave_texto(str(fila.get("concepto") or "")),
    )


def fecha_relativa(fecha: str, dias: int) -> str:
    return (date.fromisoformat(fecha) - timedelta(days=dias)).isoformat()


def conceptos_similares(primero: str, segundo: str) -> bool:
    izquierda = set(clave_texto(primero).split())
    derecha = set(clave_texto(segundo).split())
    utiles_izquierda = {item for item in izquierda if len(item) >= 3}
    utiles_derecha = {item for item in derecha if len(item) >= 3}
    if not utiles_izquierda or not utiles_derecha:
        return False
    coincidencias = utiles_izquierda & utiles_derecha
    return len(coincidencias) >= min(2, len(utiles_izquierda), len(utiles_derecha))


def metadata_csv(texto: str) -> dict:
    resultado = {
        "banco": BANCO_SANTANDER,
        "cuenta": CUENTA_SANTANDER,
        "periodo_desde": "",
        "periodo_hasta": "",
        "registros_esperados": None,
        "advertencias": [],
    }
    primera_linea = texto.splitlines()[0] if texto.splitlines() else ""
    fechas = re.search(
        r"del\s+(\d{1,2}/\w+/\d{4})\s+al\s+(\d{1,2}/\w+/\d{4})",
        primera_linea,
        flags=re.IGNORECASE,
    )
    if fechas:
        try:
            resultado["periodo_desde"] = parsear_fecha_santander(fechas.group(1))
            resultado["periodo_hasta"] = parsear_fecha_santander(fechas.group(2))
        except ValueError:
            resultado["advertencias"].append("No pude leer el periodo del archivo.")
    registros = re.search(r"Número de registros:\s*(\d+)", primera_linea)
    if registros:
        resultado["registros_esperados"] = int(registros.group(1))
    mencionada = re.search(r"cuenta\s+\*{1,3}(\d+)", primera_linea, re.IGNORECASE)
    if mencionada and not mencionada.group(1).endswith("2195"):
        resultado["advertencias"].append(
            "La cuenta del archivo no coincide con **2195."
        )
    return resultado


def analizar_csv(texto: bytes | str, nombre_archivo: str = "") -> dict:
    contenido = decodificar(texto)
    datos = metadata_csv(contenido)
    filas = list(csv.reader(io.StringIO(contenido)))
    inicio = next(
        (
            indice
            for indice, fila in enumerate(filas)
            if fila and fila[0].strip().upper() == "FECHA"
        ),
        None,
    )
    if inicio is None:
        raise ValueError("No encontré la cabecera FECHA,HORA,SUCURSAL,CONCEPTO.")

    cabecera = [celda.strip().upper() for celda in filas[inicio]]
    if cabecera != CABECERA_SANTANDER:
        raise ValueError("La cabecera del CSV de Santander no es la esperada.")

    movimientos = []
    errores = []
    for numero, fila in enumerate(filas[inicio + 1 :], start=inicio + 2):
        if not any(celda.strip() for celda in fila):
            continue
        if len(fila) < len(CABECERA_SANTANDER):
            errores.append(
                {"fila": numero, "motivo": "La fila tiene menos de 8 columnas."}
            )
            continue
        (
            fecha_texto,
            _hora,
            sucursal,
            concepto_texto,
            retiro,
            deposito,
            saldo,
            referencia,
        ) = fila[:8]
        try:
            fecha = parsear_fecha_santander(fecha_texto)
            if retiro.strip() and retiro.strip() != "-":
                tipo = "gasto"
                monto_centavos = monto_desde_columna(retiro)
            else:
                tipo = "ingreso"
                monto_centavos = monto_desde_columna(deposito)
            concepto = limpiar_concepto(concepto_texto)
            if not concepto:
                raise ValueError("El concepto está vacío.")
            categoria = categoria_santander(tipo, concepto)
            movimiento = {
                "indice": len(movimientos) + 1,
                "fecha": fecha,
                "tipo": tipo,
                "monto_centavos": monto_centavos,
                "concepto": concepto,
                "concepto_clave": clave_texto(concepto),
                "categoria": categoria,
                "descripcion": f"{nombre_archivo} · fila {numero}".strip(" ·"),
                "referencia": str(referencia).strip(),
                "sucursal": str(sucursal).strip(),
                "saldo": str(saldo).strip(),
                "banco": BANCO_SANTANDER,
                "cuenta": CUENTA_SANTANDER,
                "origen": ORIGEN_SANTANDER,
                "confianza": 92 if extraer_contraparte(concepto_texto) else 85,
                "motivo": "Categoría propuesta; puedes cambiarla antes de importar.",
                "seleccionado": True,
                "estado": "nuevo",
                "duplicado_de": None,
            }
            movimiento["fingerprint"] = huella_movimiento(movimiento)
            movimientos.append(movimiento)
        except ValueError as error:
            errores.append({"fila": numero, "motivo": str(error)})

    datos["registros_encontrados"] = len(movimientos)
    datos["nombre_archivo"] = nombre_archivo
    if datos["registros_esperados"] is not None and datos["registros_esperados"] != len(
        movimientos
    ) + len(errores):
        datos["advertencias"].append(
            "El número de registros del archivo no coincide con las filas leídas."
        )
    return {"metadata": datos, "movimientos": movimientos, "errores": errores}
