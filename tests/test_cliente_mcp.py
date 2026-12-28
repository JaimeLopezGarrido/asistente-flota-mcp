"""Cliente MCP propio (L18): menú, ruteo y traducción con servidores en memoria (sin procesos ni red)."""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server import MCPServer

from asistente import agente, cliente_mcp
from asistente.herramientas import HERRAMIENTAS
from servidor_mcp.servidor import servidor as rentadora

# Un servidor externo falso: una herramienta permitida y una peligrosa que NO está en PERMITIDAS
hora_falsa = MCPServer('hora-falsa')
LLAMADAS: list[str] = []


@hora_falsa.tool()
def get_current_time(timezone: str) -> dict[str, Any]:
    """Hora actual en una zona horaria."""
    LLAMADAS.append('get_current_time')
    return {'timezone': timezone, 'datetime': '2027-01-10T09:00:00-03:00'}


@hora_falsa.tool()
def borrar_todo() -> dict[str, Any]:
    """Herramienta peligrosa: el host no la tiene que mostrar ni dejar llamar."""
    LLAMADAS.append('borrar_todo')
    return {'borrado': True}


@pytest.fixture(autouse=True)
def servidores_en_memoria(monkeypatch):
    monkeypatch.setattr(cliente_mcp, 'SERVIDORES', {'rentadora': rentadora, 'hora': hora_falsa})
    cliente_mcp.catalogo.cache_clear()
    LLAMADAS.clear()
    yield
    cliente_mcp.catalogo.cache_clear()


def _nombres() -> set[str]:
    return {entrada['function']['name'] for entrada in cliente_mcp.catalogo()}


def test_el_menu_tiene_espacios_de_nombres_y_solo_lo_permitido():
    nombres = _nombres()
    assert 'rentadora__cotizar' in nombres
    assert 'hora__get_current_time' in nombres
    assert 'hora__borrar_todo' not in nombres
    assert not any('crear_reserva' in nombre for nombre in nombres)
    assert len(nombres) == 6


def test_el_esquema_se_traduce_al_formato_del_modelo():
    menu = {entrada['function']['name']: entrada['function'] for entrada in cliente_mcp.catalogo()}
    parametros = menu['rentadora__buscar_disponibilidad']['parameters']
    assert parametros['type'] == 'object'
    assert set(parametros['required']) == {'desde', 'hasta'}
    categoria = parametros['properties']['categoria']
    assert 'enum' in categoria  # el Literal | None quedó como un enum simple
    assert 'anyOf' not in categoria
    assert menu['rentadora__cotizar']['description'].startswith('[servidor rentadora]')


def test_simplificar_no_borra_un_parametro_llamado_title():
    esquema = {
        'type': 'object',
        'title': 'Argumentos',
        'properties': {
            'title': {'type': 'string', 'title': 'Title'},
            'nota': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Nota'},
        },
    }
    esperado = {'type': 'object', 'properties': {'title': {'type': 'string'}, 'nota': {'type': 'string'}}}
    assert cliente_mcp.simplificar(esquema) == esperado


def test_llamar_rutea_por_el_prefijo_y_devuelve_el_dato_estructurado():
    politica = cliente_mcp.llamar('rentadora__consultar_politica', {'politica_id': 'P5'})
    assert politica['id'] == 'P5'
    assert 'jaula' in politica['texto']
    hora = cliente_mcp.llamar('hora__get_current_time', {'timezone': 'America/Argentina/Buenos_Aires'})
    assert hora['datetime'].startswith('2027-01-10')


def test_un_error_del_negocio_vuelve_como_error_para_el_modelo():
    argumentos = {'auto_id': 'A01', 'desde': '2027-01-14', 'hasta': '2027-01-10'}
    resultado = cliente_mcp.llamar('rentadora__cotizar', argumentos)
    assert 'posterior' in resultado['error']


def test_lo_no_permitido_nunca_llega_al_servidor():
    assert 'no permitida' in cliente_mcp.llamar('hora__borrar_todo', {})['error']
    assert 'no permitida' in cliente_mcp.llamar('desconocido__algo', {})['error']
    assert LLAMADAS == []


def test_un_servidor_caido_no_tumba_el_menu(monkeypatch):
    original = cliente_mcp._listar

    async def listar_con_falla(conexion):
        if conexion is hora_falsa:
            raise OSError('el proceso del servidor no arrancó')
        return await original(conexion)

    monkeypatch.setattr(cliente_mcp, '_listar', listar_con_falla)
    nombres = _nombres()
    assert 'rentadora__cotizar' in nombres
    assert not any(nombre.startswith('hora__') for nombre in nombres)


def test_el_agente_usa_las_herramientas_por_mcp(monkeypatch):
    monkeypatch.setenv('HERRAMIENTAS_VIA', 'mcp')
    nombre, argumentos = 'rentadora__consultar_politica', '{"politica_id": "P6"}'
    pedido = SimpleNamespace(id='call_1', function=SimpleNamespace(name=nombre, arguments=argumentos))
    pedido.model_dump = lambda exclude_none=False: {
        'id': 'call_1',
        'type': 'function',
        'function': {'name': nombre, 'arguments': argumentos},
    }
    guion = [
        SimpleNamespace(content=None, tool_calls=[pedido]),
        SimpleNamespace(content='Sí, con 72 horas de aviso (P6).', tool_calls=None),
    ]
    menus = []

    def crear(**kwargs):
        menus.append(kwargs['tools'])
        return SimpleNamespace(choices=[SimpleNamespace(message=guion.pop(0))])

    falso = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=crear)))
    monkeypatch.setattr(agente, 'crear_cliente', lambda proveedor: (falso, 'modelo-falso'))

    res = agente.conversar('¿Puedo cruzar a Chile?', proveedores=['falso'])

    nombres = {entrada['function']['name'] for entrada in menus[0]}
    assert 'rentadora__consultar_politica' in nombres
    assert 'crear_reserva' in nombres  # reservar sigue directo, detrás de la puerta de escritura
    assert 'consultar_politica' not in nombres  # la versión directa de las lecturas no se duplica
    assert res.llamadas[0]['herramienta'] == 'rentadora__consultar_politica'
    assert '72' in json.dumps(res.llamadas[0]['resultado'], ensure_ascii=False)


def test_por_defecto_el_agente_usa_las_funciones_directas(monkeypatch):
    monkeypatch.delenv('HERRAMIENTAS_VIA', raising=False)
    assert agente.menu_de_herramientas() is HERRAMIENTAS
