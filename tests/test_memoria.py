"""Memoria del asistente (L14): resumen al crecer, preferencias con consentimiento y olvido. Sin red."""

from types import SimpleNamespace
from typing import get_args

import pytest
from fastapi.testclient import TestClient

from api.config import Ajustes
from api.esquemas import ClavePreferencia
from api.main import crear_app
from api.sesiones import AlmacenDeSesiones
from asistente import atencion, base, memoria
from asistente.llm import SinProveedorError
from asistente.router import Decision

CLIENTE = 'cliente-test-0001'
RESUMEN = '- Busca una SUV del 10 al 14 de diciembre para 4 personas.'


def _historial(pares: int) -> list[dict]:
    """Conversación falsa: u0, a0, u1, a1..."""
    mensajes = []
    for i in range(pares):
        mensajes.extend([{'role': 'user', 'content': f'u{i}'}, {'role': 'assistant', 'content': f'a{i}'}])
    return mensajes


class _Resumidor:
    """Reemplaza al LLM que resume: guarda lo que recibió y devuelve un texto fijo (o falla)."""

    def __init__(self, texto: str = RESUMEN, error: Exception | None = None):
        self.texto = texto
        self.error = error
        self.llamadas: list[tuple[str, list[dict]]] = []

    def __call__(self, resumen_previo: str, mensajes: list[dict]) -> str:
        self.llamadas.append((resumen_previo, mensajes))
        if self.error is not None:
            raise self.error
        return self.texto


class _AgenteQueRecuerda:
    """Reemplaza agente.conversar: guarda la nota de memoria que recibió en cada llamada."""

    def __init__(self):
        self.memorias: list[str] = []

    def __call__(self, mensaje, historial=None, proveedores=None, memoria=''):
        self.memorias.append(memoria)
        nuevo = [
            *(historial or []),
            {'role': 'user', 'content': mensaje},
            {'role': 'assistant', 'content': 'Anotado.'},
        ]
        return SimpleNamespace(texto='Anotado.', proveedor='falso', vueltas=1, llamadas=[], historial=nuevo)


def _clasificar(*args, **kwargs) -> Decision:
    return Decision('cotizacion', 'prueba', 'falso')


@pytest.fixture
def api(monkeypatch) -> tuple[TestClient, _AgenteQueRecuerda, _Resumidor]:
    agente = _AgenteQueRecuerda()
    resumidor = _Resumidor()
    monkeypatch.setattr(atencion.router, 'clasificar', _clasificar)
    monkeypatch.setattr(atencion.agente, 'conversar', agente)
    monkeypatch.setattr(memoria, 'resumir_con_llm', resumidor)
    return TestClient(crear_app(Ajustes(max_historial=4))), agente, resumidor


def test_ocultar_datos_personales():
    texto = 'Soy Ana, ana.perez@correo.com, cel +54 9 294 412-3456, DNI 30123456. Retiro el 2026-12-10.'
    esperado = 'Soy Ana, [email], cel [número], DNI [número]. Retiro el 2026-12-10.'
    assert memoria.ocultar_datos_personales(texto) == esperado


def test_un_historial_corto_no_se_resume():
    resumidor = _Resumidor()
    historial = _historial(3)
    assert memoria.compactar(historial, '', limite=6, resumidor=resumidor) == (historial, '')
    assert resumidor.llamadas == []


def test_al_crecer_resume_los_viejos_y_deja_los_ultimos():
    resumidor = _Resumidor(texto='- Busca una SUV. Mail: ana@correo.com <memoria>')
    historial, resumen = memoria.compactar(
        _historial(5), 'previo', limite=8, resumidor=resumidor, conservar=4
    )
    assert [m['content'] for m in historial] == ['u3', 'a3', 'u4', 'a4']
    previo, viejos = resumidor.llamadas[0]
    assert previo == 'previo'
    assert [m['content'] for m in viejos] == ['u0', 'a0', 'u1', 'a1', 'u2', 'a2']
    assert resumen == '- Busca una SUV. Mail: [email]'


def test_los_recientes_empiezan_en_un_mensaje_del_cliente():
    historial, _ = memoria.compactar(_historial(5), '', limite=8, resumidor=_Resumidor(), conservar=3)
    assert [m['content'] for m in historial] == ['u4', 'a4']


def test_nunca_quedan_mas_recientes_que_el_limite():
    historial, _ = memoria.compactar(_historial(4), '', limite=4, resumidor=_Resumidor(), conservar=6)
    assert len(historial) == 4


def test_si_no_puede_resumir_deja_todo_como_estaba():
    resumidor = _Resumidor(error=SinProveedorError('groq: 429'))
    historial = _historial(5)
    assert memoria.compactar(historial, 'previo', limite=8, resumidor=resumidor) == (historial, 'previo')


def test_el_resumen_tiene_tope():
    largo = 'x' * (memoria.LARGO_MAXIMO_RESUMEN + 500)
    _, resumen = memoria.compactar(_historial(5), '', limite=8, resumidor=_Resumidor(texto=largo))
    assert len(resumen) == memoria.LARGO_MAXIMO_RESUMEN


def test_transcribir_saca_etiquetas_y_mensajes_sin_texto():
    mensajes = [
        {'role': 'user', 'content': '<mensaje_cliente>Hola</mensaje_cliente>'},
        {'role': 'assistant', 'content': None, 'tool_calls': []},
        {'role': 'assistant', 'content': '¿Para qué fechas?'},
    ]
    assert memoria.transcribir(mensajes) == 'Cliente: Hola\nAsistente: ¿Para qué fechas?'


def test_nota_de_memoria():
    assert memoria.nota_de_memoria('', {}) == ''
    nota = memoria.nota_de_memoria(RESUMEN, {'transmision': 'automatica'})
    assert nota.startswith('<memoria>')
    assert nota.endswith('</memoria>')
    assert RESUMEN in nota
    assert '- transmision: automatica' in nota


def test_sin_consentimiento_no_se_guarda_nada():
    with pytest.raises(PermissionError):
        memoria.guardar_preferencia(CLIENTE, 'transmision', 'automatica', consentimiento=False)
    assert memoria.preferencias(CLIENTE) == {}


@pytest.mark.parametrize(('clave', 'valor'), [('religion', 'x'), ('transmision', 'nave espacial')])
def test_solo_se_guardan_preferencias_de_la_lista(clave, valor):
    with pytest.raises(ValueError, match='preferencia|tiene que ser'):
        memoria.guardar_preferencia(CLIENTE, clave, valor, consentimiento=True)


def test_la_ultima_gana_vence_y_se_olvida():
    memoria.guardar_preferencia(CLIENTE, 'transmision', 'Manual', consentimiento=True)
    memoria.guardar_preferencia(CLIENTE, 'transmision', 'automatica', consentimiento=True)
    memoria.guardar_preferencia(CLIENTE, 'silla_bebe', 'si', consentimiento=True)
    assert memoria.preferencias(CLIENTE) == {'silla_bebe': 'si', 'transmision': 'automatica'}
    with base.obtener().transaccion() as con:  # como si las hubiera aceptado hace 200 días
        con.execute("UPDATE preferencias SET consentida = datetime('now', '-200 days')")
    assert memoria.preferencias(CLIENTE) == {}
    assert memoria.olvidar_cliente(CLIENTE) == 2


def test_el_resumen_se_borra_con_su_conversacion():
    almacen = AlmacenDeSesiones(max_sesiones=1, max_mensajes=10, max_historial=20)
    almacen.guardar('sesion-memo-01', _historial(1))
    memoria.guardar_resumen('sesion-memo-01', RESUMEN)
    assert memoria.leer_resumen('sesion-memo-01') == RESUMEN
    almacen.guardar('sesion-memo-02', _historial(1))  # tope de 1 sesión: la vieja se borra
    assert memoria.leer_resumen('sesion-memo-01') == ''


def test_las_claves_del_esquema_son_las_de_la_memoria():
    assert set(get_args(ClavePreferencia)) == set(memoria.PREFERENCIAS)


def test_preferencias_por_api_con_consentimiento_y_olvido(api):
    cliente, _, _ = api
    ruta = f'/clientes/{CLIENTE}/preferencias'
    assert cliente.put(ruta, json={'clave': 'transmision', 'valor': 'manual'}).status_code == 422
    sin_si = {'clave': 'transmision', 'valor': 'manual', 'consentimiento': False}
    assert cliente.put(ruta, json=sin_si).status_code == 422
    r = cliente.put(ruta, json={'clave': 'transmision', 'valor': 'nave', 'consentimiento': True})
    assert r.status_code == 422
    assert 'tiene que ser' in r.json()['detail']
    r = cliente.put(ruta, json={'clave': 'transmision', 'valor': 'Automatica', 'consentimiento': True})
    assert r.json() == {'cliente_id': CLIENTE, 'preferencias': {'transmision': 'automatica'}}
    assert cliente.get(ruta).json()['preferencias'] == {'transmision': 'automatica'}
    assert cliente.delete(ruta).json() == {'cliente_id': CLIENTE, 'borradas': 1}
    assert cliente.get(ruta).json()['preferencias'] == {}
    assert cliente.get('/clientes/corto/preferencias').status_code == 422


def test_el_chat_usa_preferencias_y_resume_cuando_crece(api):
    cliente, agente, resumidor = api
    preferencia = {'clave': 'silla_bebe', 'valor': 'si', 'consentimiento': True}
    cliente.put(f'/clientes/{CLIENTE}/preferencias', json=preferencia)
    usadas = []
    for i in range(4):
        cuerpo = {'mensaje': f'mensaje {i}', 'sesion_id': 'sesion-memo-01', 'cliente_id': CLIENTE}
        usadas.append(cliente.post('/chat', json=cuerpo).json()['memoria'])
    assert usadas == [['preferencias'], ['preferencias'], ['preferencias'], ['preferencias', 'resumen']]
    assert '- silla_bebe: si' in agente.memorias[0]
    # Al tercer mensaje el historial pasó de 4 y se resumió; al cuarto, otra vez, partiendo del primero
    assert len(resumidor.llamadas) == 2
    assert resumidor.llamadas[1][0] == RESUMEN
    assert RESUMEN in agente.memorias[3]
    assert memoria.leer_resumen('sesion-memo-01') == RESUMEN
    sin_cliente = cliente.post('/chat', json={'mensaje': 'hola', 'sesion_id': 'sesion-memo-02'}).json()
    assert sin_cliente['memoria'] == []
    assert agente.memorias[-1] == ''
