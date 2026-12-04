"""Aprobación humana (L15): bandeja, decisiones seguras de reintentar, auditoría y estado. Sin red."""

import json
from datetime import date
from threading import Thread

import pytest
from fastapi.testclient import TestClient

from api.config import Ajustes
from api.main import crear_app
from asistente import herramientas as h
from asistente.aprobaciones import BandejaDeAprobacion, ErrorDeDecision
from asistente.reservas import RegistroReservas
from scripts import bandeja

HOY = date(2026, 11, 20)
PEDIDO = {'auto_id': 'A02', 'desde': '2026-12-10', 'hasta': '2026-12-14', 'nombre': 'Ana Pérez'}


@pytest.fixture
def registro() -> RegistroReservas:
    return RegistroReservas(hoy=lambda: HOY)


@pytest.fixture
def bandeja_hoy() -> BandejaDeAprobacion:
    return BandejaDeAprobacion(hoy=lambda: HOY)


@pytest.fixture
def reserva_id(registro) -> str:
    """Una reserva que el cliente acaba de confirmar: pendiente de aprobación."""
    borrador = registro.preparar(PEDIDO)
    return registro.confirmar(borrador['borrador_id'])['reserva_id']


def test_la_reserva_nueva_aparece_en_la_bandeja(bandeja_hoy, reserva_id):
    pendientes = bandeja_hoy.pendientes()
    assert [p['reserva_id'] for p in pendientes] == [reserva_id]
    assert pendientes[0]['modelo'] == 'Volkswagen Polo'
    assert pendientes[0]['nombre'] == 'Ana Pérez'


def test_la_mas_vieja_primero(bandeja_hoy, registro, reserva_id, base_temporal):
    borrador = registro.preparar({**PEDIDO, 'auto_id': 'A04', 'nombre': 'Beto Gómez'})
    otra = registro.confirmar(borrador['borrador_id'])['reserva_id']
    with base_temporal.transaccion() as con:  # como si Beto hubiera reservado hace dos semanas
        con.execute("UPDATE reservas SET creada = '2026-11-06 10:00:00' WHERE id = ?", (otra,))
    assert [p['reserva_id'] for p in bandeja_hoy.pendientes()] == [otra, reserva_id]


def test_aprobar_dos_veces_es_seguro(bandeja_hoy, reserva_id, base_temporal):
    primera = bandeja_hoy.decidir(reserva_id, 'aprobar', 'operador1')
    segunda = bandeja_hoy.decidir(reserva_id, 'aprobar', 'otro_operador')
    assert (primera['estado'], primera['ya_decidida']) == ('aprobada', False)
    assert (segunda['estado'], segunda['ya_decidida']) == ('aprobada', True)
    assert segunda['operador'] == 'operador1'  # el reintento no pisa quién decidió
    with base_temporal.conexion() as con:
        assert con.execute('SELECT COUNT(*) FROM decisiones').fetchone()[0] == 1
    assert bandeja_hoy.pendientes() == []


def test_una_decision_contraria_es_un_conflicto(bandeja_hoy, reserva_id):
    bandeja_hoy.decidir(reserva_id, 'aprobar', 'operador1')
    with pytest.raises(ErrorDeDecision, match='ya está aprobada'):
        bandeja_hoy.decidir(reserva_id, 'rechazar', 'operador2', motivo='me equivoqué')
    assert bandeja_hoy.estado_para_cliente(reserva_id)['estado'] == 'aprobada'


def test_rechazar_pide_motivo_y_libera_el_auto(bandeja_hoy, registro, reserva_id, base_temporal):
    with pytest.raises(ErrorDeDecision, match='motivo'):
        bandeja_hoy.decidir(reserva_id, 'rechazar', 'operador1')
    r = bandeja_hoy.decidir(reserva_id, 'rechazar', 'operador1', motivo='  El auto entra a service  ')
    assert r['estado'] == 'cancelada'
    with base_temporal.conexion() as con:
        fila = con.execute('SELECT decision, operador, motivo FROM decisiones').fetchone()
    assert dict(fila) == {
        'decision': 'rechazada',
        'operador': 'operador1',
        'motivo': 'El auto entra a service',
    }
    # El auto vuelve a estar libre en esas fechas: otro cliente puede pedirlo
    assert registro.preparar({**PEDIDO, 'nombre': 'Beto Gómez'})['borrador_id'].startswith('B-')


def test_diez_decisiones_a_la_vez_una_sola_gana(bandeja_hoy, reserva_id, base_temporal):
    resultados: list[str] = []

    def decidir(decision: str) -> None:
        try:
            r = bandeja_hoy.decidir(reserva_id, decision, 'operador1', motivo='prueba')
            resultados.append(r['estado'])
        except ErrorDeDecision:
            resultados.append('conflicto')

    hilos = [Thread(target=decidir, args=('aprobar' if i % 2 else 'rechazar',)) for i in range(10)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    with base_temporal.conexion() as con:
        decisiones = con.execute('SELECT decision FROM decisiones').fetchall()
    assert len(decisiones) == 1
    ganadora = 'aprobada' if decisiones[0]['decision'] == 'aprobada' else 'cancelada'
    assert resultados.count(ganadora) == 5
    assert resultados.count('conflicto') == 5


@pytest.mark.parametrize(
    ('codigo', 'operador', 'error'),
    [
        ('R-123', 'operador1', 'código de reserva'),
        ('R-ABCDEF12', 'Ana Gómez', 'operador'),
        ('R-ABCDEF12', '', 'operador'),
        ('R-ABCDEF12', 'operador1', 'no existe'),
    ],
)
def test_valida_codigo_operador_y_existencia(bandeja_hoy, codigo, operador, error):
    with pytest.raises(ErrorDeDecision, match=error):
        bandeja_hoy.decidir(codigo, 'aprobar', operador)


def test_no_se_aprueba_si_la_fecha_de_retiro_ya_paso(reserva_id):
    tarde = BandejaDeAprobacion(hoy=lambda: date(2026, 12, 11))
    with pytest.raises(ErrorDeDecision, match='ya pasó'):
        tarde.decidir(reserva_id, 'aprobar', 'operador1')
    r = tarde.decidir(reserva_id, 'rechazar', 'operador1', motivo='Nadie la revisó a tiempo')
    assert r['estado'] == 'cancelada'


def test_lo_que_ve_el_cliente(bandeja_hoy, reserva_id):
    antes = bandeja_hoy.estado_para_cliente(reserva_id.lower())
    assert antes['estado'] == 'pendiente_de_aprobacion'
    assert 'pendiente' in antes['mensaje']
    assert 'nombre' not in antes  # con el código se ve el estado, no los datos personales
    bandeja_hoy.decidir(reserva_id, 'rechazar', 'operador1', motivo='El auto entra a service')
    despues = bandeja_hoy.estado_para_cliente(reserva_id)
    assert despues['estado'] == 'cancelada'
    assert despues['mensaje'].endswith('Motivo: El auto entra a service')


def test_la_herramienta_consultar_reserva(reserva_id):
    assert 'consultar_reserva' in h.FUNCIONES
    assert 'consultar_reserva' not in h.HERRAMIENTAS_DE_ESCRITURA  # solo lee: no pasa por la puerta
    estado = json.loads(h.ejecutar('consultar_reserva', {'reserva_id': reserva_id}))
    assert estado['estado'] == 'pendiente_de_aprobacion'
    error = json.loads(h.ejecutar('consultar_reserva', {'reserva_id': 'R-00000000'}))
    assert 'no encuentro' in error['error']


def test_api_estado_de_reserva(reserva_id):
    cliente = TestClient(crear_app(Ajustes()))
    r = cliente.get(f'/reservas/{reserva_id}')
    assert r.status_code == 200
    assert r.json()['estado'] == 'pendiente_de_aprobacion'
    assert 'nombre' not in r.json()
    assert cliente.get('/reservas/R-00000000').status_code == 404
    assert cliente.get('/reservas/cualquier-cosa').status_code == 422


def test_el_comando_de_la_bandeja(monkeypatch, capsys, bandeja_hoy, reserva_id):
    monkeypatch.setattr(bandeja, 'BANDEJA', bandeja_hoy)
    monkeypatch.setattr(bandeja, 'load_dotenv', lambda: None)
    assert bandeja.main([]) == 0
    assert reserva_id in capsys.readouterr().out
    assert bandeja.main(['aprobar', reserva_id, '--operador', 'operador1']) == 0
    assert '-> aprobada' in capsys.readouterr().out
    assert bandeja.main(['aprobar', reserva_id, '--operador', 'operador1']) == 0
    assert 'ya estaba aprobada' in capsys.readouterr().out
    assert bandeja.main(['rechazar', reserva_id, '--operador', 'operador1', '--motivo', 'x']) == 1
    assert 'No se pudo' in capsys.readouterr().err
    assert bandeja.main([]) == 0
    assert 'No hay reservas pendientes' in capsys.readouterr().out
