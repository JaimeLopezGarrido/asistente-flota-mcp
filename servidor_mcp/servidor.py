"""Servidor MCP de la rentadora (L17): las herramientas de LECTURA del asistente, para cualquier host.

Claude Code, Claude Desktop, Cursor o un cliente propio (L18) lo lanzan como proceso y le hablan
por stdio. La lógica no se copia: cada herramienta llama a asistente/herramientas.py, la misma que
usa el agente del chat. Las de escritura (preparar_reserva y crear_reserva) NO se exponen: reservar
sigue pasando por la puerta de escritura y la aprobación humana del agente (ADR 0018 y ADR 0020).

En stdio, stdout es del protocolo: nada de print. Los logs van a stderr con logging.

Uso (normalmente lo lanza el host, no vos):
    python -m servidor_mcp.servidor
"""

import logging
from collections.abc import Callable
from typing import Annotated, Any, Literal

from dotenv import load_dotenv
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from asistente import herramientas as h

log = logging.getLogger(__name__)

# Pistas para el host (L06): no cambian nada, no borran nada y repetirlas da lo mismo
LECTURA = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

Fecha = Annotated[str, Field(description='Fecha AAAA-MM-DD, por ejemplo 2027-01-10')]
AutoId = Annotated[str, Field(description='Id del auto (de buscar_disponibilidad), por ejemplo A03')]
Categoria = Literal['economico', 'suv', 'camioneta', 'familiar']
PoliticaId = Literal['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9', 'P10']

servidor = MCPServer(
    'rentadora',
    instructions=(
        'Herramientas de una rentadora de autos de Bariloche (datos ficticios). Los precios salen '
        'siempre de cotizar: nunca los calcules. Este servidor solo consulta: no reserva nada.'
    ),
)


def _correr(funcion: Callable[..., dict], **argumentos) -> dict:
    """Corre una herramienta del asistente; sus errores esperables vuelven como isError al modelo."""
    try:
        return funcion(**argumentos)
    except h.ErrorHerramienta as e:
        log.info('herramienta %s -> error esperable', funcion.__name__)
        raise ToolError(str(e)) from None


@servidor.tool(title='Autos libres entre dos fechas', annotations=LECTURA)
def buscar_disponibilidad(
    desde: Fecha,
    hasta: Fecha,
    categoria: Categoria | None = None,
    cruce_chile: bool = False,
) -> dict[str, Any]:
    """Lista los autos libres entre desde (día de retiro) y hasta (día de devolución).

    Usala siempre que pregunten qué autos hay o si hay disponibilidad. categoria filtra por tipo
    de auto; cruce_chile=true trae solo autos con permiso para cruzar.
    """
    return _correr(
        h.buscar_disponibilidad, desde=desde, hasta=hasta, categoria=categoria, cruce_chile=cruce_chile
    )


@servidor.tool(title='Cotizar un auto', annotations=LECTURA)
def cotizar(
    auto_id: AutoId,
    desde: Fecha,
    hasta: Fecha,
    retiro_aeropuerto: bool = False,
    mascota: bool = False,
    cruce_chile: bool = False,
) -> dict[str, Any]:
    """Precio total de UN auto entre dos fechas, con temporada alta, cargos extra y políticas.

    Nunca calcules precios sin esta herramienta.
    """
    return _correr(
        h.cotizar,
        auto_id=auto_id,
        desde=desde,
        hasta=hasta,
        retiro_aeropuerto=retiro_aeropuerto,
        mascota=mascota,
        cruce_chile=cruce_chile,
    )


@servidor.tool(title='Texto de una política', annotations=LECTURA)
def consultar_politica(politica_id: PoliticaId) -> dict[str, Any]:
    """Texto de una política: P1 requisitos, P2 garantía, P3 kilometraje, P4 horarios y aeropuerto,
    P5 mascotas, P6 cruce a Chile, P7 pagos, P8 cancelación, P9 combustible, P10 invierno."""
    return _correr(h.consultar_politica, politica_id=politica_id)


@servidor.tool(title='Buscar en el manual del cliente', annotations=LECTURA)
def buscar_manual(
    consulta: Annotated[str, Field(min_length=2, description='Qué buscar, en pocas palabras')],
) -> dict[str, Any]:
    """Busca en el manual procedimientos que no están en P1 a P10 (pinchaduras, accidentes,
    multas, seguro, devolución, sillas para bebé). Devuelve fragmentos con su cita [pág. N], o
    encontrado false si el manual no lo cubre: en ese caso no respondas de memoria."""
    return _correr(h.buscar_manual, consulta=consulta)


@servidor.tool(title='Estado de una reserva', annotations=LECTURA)
def consultar_reserva(
    reserva_id: Annotated[str, Field(description='Código de la reserva, por ejemplo R-1A2B3C4D')],
) -> dict[str, Any]:
    """Estado de una reserva por su código: pendiente de aprobación, aprobada o cancelada."""
    return _correr(h.consultar_reserva, reserva_id=reserva_id)


@servidor.resource(
    'rentadora://politicas', name='politicas', title='Políticas P1 a P10', mime_type='text/markdown'
)
def politicas() -> str:
    """Las diez políticas de la rentadora, completas, para adjuntarlas al contexto."""
    return h.POLITICAS.read_text(encoding='utf-8')


@servidor.prompt(title='Cotizar un viaje de punta a punta')
def cotizar_viaje(desde: str, hasta: str, personas: str = '2') -> str:
    """Arma el pedido para buscar, elegir y cotizar el auto más conveniente."""
    return (
        f'Quiero alquilar un auto del {desde} al {hasta} para {personas} personas. '
        'Usá buscar_disponibilidad, elegí el más barato que tenga plazas suficientes, '
        'cotizalo con cotizar y mostrame el total, los km incluidos y las políticas que aplican.'
    )


def main() -> None:
    """Arranca por stdio (el transporte por defecto de run())."""
    load_dotenv(h.RAIZ / '.env')  # ruta completa: el host puede lanzarnos desde otra carpeta
    log.info('servidor MCP rentadora: escuchando por stdio')
    servidor.run()


if __name__ == '__main__':
    main()
