import sys
from collections.abc import Callable
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.agent.session import AgentSession
from backend.core.config import MODELOS_DISPONIBLES, PROVEEDORES
from backend.notion.client import obtener_id_database
from backend.notion.config import NOMBRE_AGENDA
from backend.notion.repository import NotionAgendaRepository
from backend.providers.base import ProviderConfig

Entrada = Callable[[str], str]
Salida = Callable[[str], None]


def elegir_modelo(
    entrada: Entrada = input,
    salida: Salida = print,
) -> ProviderConfig:
    """Muestra un menú numerado y devuelve el modelo seleccionado."""

    salida("")
    salida("=" * 50)
    salida("              SELECCIONA EL MODELO")
    salida("=" * 50)

    for numero, opcion in enumerate(MODELOS_DISPONIBLES, start=1):
        salida(f"{numero}) {opcion['label']:<20} - {opcion['model']}")

    numero_otro = len(MODELOS_DISPONIBLES) + 1
    salida(f"{numero_otro}) Otro modelo...")
    salida("=" * 50)

    while True:
        respuesta = entrada("Número [1]: ").strip()

        if not respuesta:
            opcion = MODELOS_DISPONIBLES[0]
            return ProviderConfig(
                provider=opcion["provider"],
                model=opcion["model"],
            )

        try:
            numero = int(respuesta)
        except ValueError:
            salida("Escribe un número válido.")
            continue

        if 1 <= numero <= len(MODELOS_DISPONIBLES):
            opcion = MODELOS_DISPONIBLES[numero - 1]
            return ProviderConfig(
                provider=opcion["provider"],
                model=opcion["model"],
            )

        if numero == numero_otro:
            return _pedir_modelo_personalizado(entrada, salida)

        salida("Opción fuera de rango.")


def _pedir_modelo_personalizado(
    entrada: Entrada,
    salida: Salida,
) -> ProviderConfig:
    salida("")
    salida("Proveedores disponibles:")
    for numero, proveedor in enumerate(PROVEEDORES, start=1):
        salida(f"{numero}) {proveedor}")

    while True:
        respuesta = entrada("Proveedor [1]: ").strip()

        if not respuesta:
            proveedor = PROVEEDORES[0]
            break

        if respuesta.isdigit():
            numero = int(respuesta)
            if 1 <= numero <= len(PROVEEDORES):
                proveedor = PROVEEDORES[numero - 1]
                break
        elif respuesta in PROVEEDORES:
            proveedor = respuesta
            break

        salida("Proveedor inválido.")

    while True:
        modelo = entrada("Modelo: ").strip()
        if modelo:
            return ProviderConfig(provider=proveedor, model=modelo)
        salida("El nombre del modelo no puede estar vacío.")


def _mostrar_modelo(session: AgentSession) -> None:
    config = session.provider_config
    print(f"\nModelo activo: {config.provider} - {config.model}")


def _crear_sesion(agenda: NotionAgendaRepository) -> AgentSession:
    config = elegir_modelo()

    while True:
        try:
            return AgentSession(config, agenda)
        except Exception as error:  # noqa: BLE001
            print(
                f"\n[ERROR] No se pudo iniciar "
                f"{config.provider} - {config.model}: {error}"
            )
            config = elegir_modelo()


def main() -> None:
    print("=" * 50)
    print("            AGENTE DE NOTION")
    print("=" * 50)

    database_id = obtener_id_database(NOMBRE_AGENDA)

    if not database_id:
        print(f"\n[ERROR] No se encontró la base de datos '{NOMBRE_AGENDA}' en Notion.")
        return

    session = _crear_sesion(NotionAgendaRepository(database_id, NOMBRE_AGENDA))
    _mostrar_modelo(session)

    print("\nComandos: /modelo, /limpiar, salir\n")

    while True:
        user_input = input("Tú: ").strip()

        if user_input.lower() in {"salir", "exit", "quit", "/salir"}:
            print("\nHasta luego!")
            break

        if not user_input:
            continue

        if user_input.lower() in {"/modelo", "/model"}:
            nuevo_config = elegir_modelo()
            try:
                session.switch_model(nuevo_config)
                print(
                    f"\nModelo cambiado a {nuevo_config.provider} - "
                    f"{nuevo_config.model}. "
                    f"Historial conservado "
                    f"({len(session.messages) - 1} mensajes)."
                )
            except Exception as error:  # noqa: BLE001
                print(f"\n[ERROR] No se pudo cambiar de modelo: {error}")
            continue

        if user_input.lower() in {"/limpiar", "/reset"}:
            session.reset()
            print("\nHistorial borrado. La conversación empieza de nuevo.")
            continue

        if user_input.lower() in {"/ayuda", "/help"}:
            print(
                "\nComandos disponibles:"
                "\n  /modelo   Cambiar de modelo conservando el historial."
                "\n  /limpiar  Borrar el historial de la conversación."
                "\n  salir     Terminar el programa."
            )
            continue

        try:
            print("\nPensando...")
            response = session.send(user_input)
            print(f"\nAgente: {response}")
        except Exception as error:  # noqa: BLE001
            print(f"\n[ERROR] {error}")

        print("\n" + "-" * 50)


if __name__ == "__main__":
    main()
