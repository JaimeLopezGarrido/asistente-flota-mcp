"""Servidor MCP (L17): se prueba con el cliente del SDK conectado en memoria, sin procesos ni red."""

import pytest
from mcp import Client
from mcp.types import TextResourceContents

from servidor_mcp.servidor import servidor

pytestmark = pytest.mark.anyio

DE_LECTURA = {'buscar_disponibilidad', 'cotizar', 'consultar_politica', 'buscar_manual', 'consultar_reserva'}


@pytest.fixture
def anyio_backend() -> str:
    return 'asyncio'


@pytest.fixture
async def cliente():
    async with Client(servidor, raise_exceptions=True) as conectado:
        yield conectado


async def test_expone_solo_las_herramientas_de_lectura(cliente):
    resultado = await cliente.list_tools()
    nombres = {herramienta.name for herramienta in resultado.tools}
    assert nombres == DE_LECTURA
    assert 'crear_reserva' not in nombres
    assert all(t.annotations and t.annotations.read_only_hint for t in resultado.tools)


async def test_el_esquema_sale_de_los_tipos(cliente):
    resultado = await cliente.list_tools()
    cotizar = next(t for t in resultado.tools if t.name == 'cotizar')
    assert set(cotizar.input_schema['required']) == {'auto_id', 'desde', 'hasta'}
    assert 'mascota' in cotizar.input_schema['properties']


async def test_llamar_una_herramienta(cliente):
    resultado = await cliente.call_tool('consultar_politica', {'politica_id': 'P5'})
    assert not resultado.is_error
    assert resultado.structured_content['id'] == 'P5'
    assert 'jaula' in resultado.structured_content['texto']


async def test_un_error_del_negocio_vuelve_como_is_error(cliente):
    argumentos = {'auto_id': 'A01', 'desde': '2027-01-14', 'hasta': '2027-01-10'}
    resultado = await cliente.call_tool('cotizar', argumentos)
    assert resultado.is_error
    assert 'posterior' in resultado.content[0].text


async def test_un_argumento_fuera_del_enum_se_rechaza(cliente):
    resultado = await cliente.call_tool('consultar_politica', {'politica_id': 'P99'})
    assert resultado.is_error


async def test_el_recurso_de_politicas(cliente):
    resultado = await cliente.read_resource('rentadora://politicas')
    contenido = resultado.contents[0]
    assert isinstance(contenido, TextResourceContents)
    assert 'P6. Cruce a Chile' in contenido.text


async def test_el_prompt_arma_el_pedido(cliente):
    resultado = await cliente.get_prompt('cotizar_viaje', {'desde': '2027-01-10', 'hasta': '2027-01-14'})
    texto = resultado.messages[0].content.text
    assert '2027-01-10' in texto
    assert 'buscar_disponibilidad' in texto
