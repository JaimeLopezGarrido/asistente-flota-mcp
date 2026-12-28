"""Cliente MCP propio (L18): el agente usa herramientas de servidores MCP como si fueran suyas.

El host (nuestro agente) crea un cliente por servidor y hace de puente con el function calling:
- Descubre: tools/list de cada servidor, página por página (cursor), con tope de tiempo y de páginas.
- Filtra: solo pasan las herramientas de PERMITIDAS. Decide el host, no el servidor: las
  anotaciones (readOnlyHint) son pistas que un servidor ajeno puede declarar mal.
- Traduce: inputSchema de MCP -> parameters del formato compatible con OpenAI, con el nombre
  servidor__herramienta (espacio de nombres: dos servidores pueden repetir un nombre).
- Rutea: el prefijo dice a qué servidor va el tools/call; el resultado vuelve como dict.

Cada operación abre la conexión, hace el pedido y la cierra: simple y suficiente para la demo
(un host de producción la deja abierta; ver ADR 0021). Necesita el paquete mcp
(requirements-dev.txt): el agente lo importa solo con HERRAMIENTAS_VIA=mcp.
"""

import logging
import sys
from functools import lru_cache
from typing import Any

import anyio
from mcp import Client, StdioServerParameters
from mcp.types import CallToolResult, TextContent, Tool

from asistente.herramientas import RAIZ

log = logging.getLogger(__name__)

SEPARADOR = '__'
TIMEOUT_MCP = 20  # segundos por operación, incluido lanzar el proceso del servidor
MAX_PAGINAS = 20  # tope de tools/list: un servidor roto no nos deja dando vueltas para siempre
MAX_TEXTO = 8000  # caracteres: un resultado ajeno no puede llenarnos el contexto
MAX_DESCRIPCION = 1024

# Cómo se lanza cada servidor por stdio. El proceso hijo NO hereda tu entorno: el SDK le pasa solo
# PATH, HOME, USER y pocas más, y lo que pongas en env. Ninguna clave viaja por acá.
SERVIDORES: dict[str, Any] = {
    'rentadora': StdioServerParameters(
        command=sys.executable,
        args=['-m', 'servidor_mcp.servidor'],
        env={'PYTHONPATH': str(RAIZ)},
        cwd=RAIZ,
    ),
    # Externo oficial de solo lectura, en su propio entorno y con versión fijada (requirements-externos.txt)
    'hora': StdioServerParameters(
        command=str(RAIZ / '.venv-externos' / 'bin' / 'mcp-server-time'),
        args=['--local-timezone', 'America/Argentina/Buenos_Aires'],
    ),
}

# Mínimo privilegio: lo que no está acá no existe para el modelo, aunque el servidor lo ofrezca
PERMITIDAS: dict[str, frozenset[str]] = {
    'rentadora': frozenset(
        {'buscar_disponibilidad', 'cotizar', 'consultar_politica', 'buscar_manual', 'consultar_reserva'}
    ),
    'hora': frozenset({'get_current_time', 'convert_time'}),
}


def simplificar(esquema: Any) -> Any:
    """JSON schema de MCP -> el subconjunto que aceptan todos los proveedores.

    Saca los title que agrega Pydantic y convierte «X o null» (anyOf) en X: el parámetro ya es
    opcional porque no figura en required. Los nombres de los parámetros no se tocan.
    """
    if not isinstance(esquema, dict):
        return esquema
    opciones = esquema.get('anyOf')
    if isinstance(opciones, list):
        no_nulas = [o for o in opciones if o != {'type': 'null'}]
        if len(no_nulas) == 1:
            resto = {k: v for k, v in esquema.items() if k not in ('anyOf', 'default')}
            return simplificar({**no_nulas[0], **resto})
    limpio: dict[str, Any] = {}
    for clave, valor in esquema.items():
        if clave == 'title':
            continue
        if clave == 'properties' and isinstance(valor, dict):
            limpio[clave] = {nombre: simplificar(sub) for nombre, sub in valor.items()}
        elif clave == 'items':
            limpio[clave] = simplificar(valor)
        else:
            limpio[clave] = valor
    return limpio


def a_formato_openai(servidor: str, herramienta: Tool) -> dict:
    """Una herramienta MCP como entrada del menú del modelo (formato compatible con OpenAI)."""
    parametros = simplificar(dict(herramienta.input_schema))
    parametros.setdefault('properties', {})
    descripcion = (herramienta.description or herramienta.title or herramienta.name).strip()
    funcion = {
        'name': f'{servidor}{SEPARADOR}{herramienta.name}',
        'description': f'[servidor {servidor}] {descripcion}'[:MAX_DESCRIPCION],
        'parameters': parametros,
    }
    return {'type': 'function', 'function': funcion}


async def _listar(conexion: Any) -> list[Tool]:
    """Descubre las herramientas de un servidor: tools/list página por página (cursor opaco)."""
    herramientas: list[Tool] = []
    cursor: str | None = None
    with anyio.fail_after(TIMEOUT_MCP):
        async with Client(conexion) as cliente:
            for _ in range(MAX_PAGINAS):
                pagina = await cliente.list_tools(cursor=cursor)
                herramientas.extend(pagina.tools)
                cursor = pagina.next_cursor
                if cursor is None:  # sin cursor = última página
                    break
    return herramientas


async def _llamar(conexion: Any, herramienta: str, argumentos: dict) -> CallToolResult:
    """tools/call en el servidor que corresponde, con tope de tiempo."""
    with anyio.fail_after(TIMEOUT_MCP):
        async with Client(conexion) as cliente:
            return await cliente.call_tool(herramienta, argumentos)


@lru_cache(maxsize=1)
def catalogo() -> tuple[dict, ...]:
    """El menú de todos los servidores, filtrado y traducido. Se arma una vez por proceso."""
    menu: list[dict] = []
    for servidor, conexion in SERVIDORES.items():
        try:
            herramientas = anyio.run(_listar, conexion)
        except Exception as e:  # noqa: BLE001 (un servidor caído no tumba al agente: se saltea)
            log.warning('servidor MCP %s no disponible: %s', servidor, e)
            continue
        permitidas = PERMITIDAS.get(servidor, frozenset())
        for herramienta in herramientas:
            nombre = f'{servidor}{SEPARADOR}{herramienta.name}'
            if herramienta.name in permitidas:
                menu.append(a_formato_openai(servidor, herramienta))
            else:
                log.warning('%s no está en PERMITIDAS: no llega al modelo', nombre)
    return tuple(menu)


def a_dato(resultado: CallToolResult) -> dict:
    """Resultado de tools/call -> dict para el modelo (mismo formato que las funciones directas)."""
    texto = ' '.join(b.text for b in resultado.content if isinstance(b, TextContent))[:MAX_TEXTO]
    if resultado.is_error:
        return {'error': texto or 'la herramienta falló sin dar detalles'}
    if isinstance(resultado.structured_content, dict):
        return resultado.structured_content
    return {'texto': texto}


def llamar(nombre: str, argumentos: dict) -> dict:
    """Rutea servidor__herramienta a su servidor. Nunca lanza: los errores vuelven como dato."""
    servidor, _, herramienta = nombre.partition(SEPARADOR)
    if servidor not in SERVIDORES or herramienta not in PERMITIDAS.get(servidor, frozenset()):
        log.warning('pedido de herramienta no permitida: %s', nombre)
        return {'error': f'herramienta no permitida: {nombre}'}
    try:
        resultado = anyio.run(_llamar, SERVIDORES[servidor], herramienta, argumentos)
    except Exception as e:  # noqa: BLE001 (proceso, protocolo o timeout: vuelve al modelo como dato)
        log.warning('falla MCP en %s: %s', nombre, type(e).__name__)
        return {'error': f'no pude usar {nombre}; probá de nuevo o derivá', 'reintentable': True}
    return a_dato(resultado)
