"""Citas, negativa sin evidencia y recuperación con respaldo (L11): sin red y sin modelo."""

from types import SimpleNamespace

from asistente import atencion, herramientas
from asistente.router import Decision
from rag import citas, recuperar

FRAGMENTOS = [
    {'pagina': 7, 'seccion': '6. Qué hacer si...', 'texto': 'Pinchadura: cambiá la rueda de auxilio.'},
    {'pagina': 9, 'seccion': '8. Daños, seguro y franquicia', 'texto': 'La franquicia es de $ 900.000.'},
]


def _no_llamar(pregunta):
    raise AssertionError('no tenía que usar la búsqueda híbrida')


def _agente_falso(texto: str, fragmentos: list[dict]):
    """Reemplaza agente.conversar: 'buscó' en el manual y respondió el texto dado."""

    def conversar(mensaje, historial=None, proveedores=None, memoria=''):
        llamada = {
            'herramienta': 'buscar_manual',
            'argumentos': {'consulta': mensaje},
            'resultado': citas.evidencia(fragmentos),
        }
        nuevo = [{'role': 'user', 'content': mensaje}, {'role': 'assistant', 'content': texto}]
        return SimpleNamespace(
            texto=texto, proveedor='falso', vueltas=2, llamadas=[llamada], historial=nuevo
        )

    return conversar


def _al_agente(monkeypatch, texto: str, fragmentos: list[dict]) -> None:
    decision = Decision('cotizacion', 'prueba', 'falso')
    monkeypatch.setattr(atencion.router, 'clasificar', lambda *args, **kwargs: decision)
    monkeypatch.setattr(atencion.agente, 'conversar', _agente_falso(texto, fragmentos))


def test_lee_citas_en_varios_formatos():
    texto = 'Cambiá la rueda [pág. 7]. Franquicia (págs. 9 y 10). Ver pag 3, 4.'
    assert citas.paginas_citadas(texto) == {3, 4, 7, 9, 10}
    assert citas.paginas_citadas('La página 7 lo explica, pero no es una cita.') == set()


def test_verificar_separa_validas_e_inventadas():
    revision = citas.verificar('Cambiá la rueda [pág. 7]. Te cubre el seguro [pág. 4].', FRAGMENTOS)
    assert revision.validas == {7}
    assert revision.inventadas == {4}
    assert not revision.ok


def test_una_respuesta_sin_citas_no_se_bloquea():
    assert citas.verificar('No lo encuentro en el manual.', []).ok


def test_evidencia_trae_la_cita_lista_para_copiar():
    salida = citas.evidencia(FRAGMENTOS)
    assert salida['encontrado'] is True
    assert [f['cita'] for f in salida['fragmentos']] == ['[pág. 7]', '[pág. 9]']


def test_evidencia_vacia_pide_no_responder_de_memoria():
    salida = citas.evidencia([])
    assert salida == {'encontrado': False, 'fragmentos': [], 'aviso': citas.AVISO_SIN_EVIDENCIA}


def test_buscar_manual_usa_qdrant_si_esta(monkeypatch):
    resultado = [{**FRAGMENTOS[0], 'puntaje': 0.8, 'modo': 'qdrant'}]
    monkeypatch.setattr(recuperar, '_con_qdrant', lambda pregunta, modo: resultado)
    monkeypatch.setattr(recuperar.hibrida, 'buscar', _no_llamar)
    assert herramientas.buscar_manual('pinché una goma')['fragmentos'][0]['cita'] == '[pág. 7]'


def test_buscar_manual_cae_a_la_hibrida_si_no_hay_qdrant(monkeypatch):
    monkeypatch.setattr(recuperar.hibrida, 'buscar', lambda pregunta: [FRAGMENTOS[1]])
    assert herramientas.buscar_manual('franquicia')['fragmentos'][0]['pagina'] == 9


def test_qdrant_vacio_es_sin_evidencia_y_no_usa_el_respaldo(monkeypatch):
    monkeypatch.setattr(recuperar, '_con_qdrant', lambda pregunta, modo: [])
    monkeypatch.setattr(recuperar.hibrida, 'buscar', _no_llamar)
    assert herramientas.buscar_manual('moto de nieve')['encontrado'] is False


def test_cita_valida_se_muestra_con_su_fuente(monkeypatch):
    _al_agente(monkeypatch, 'Cambiá la rueda por la de auxilio [pág. 7].', FRAGMENTOS)
    res = atencion.atender('Pinché una goma')
    assert res.texto.endswith('[pág. 7].')
    assert [f['pagina'] for f in res.fuentes] == [7]
    assert res.derivar_a_humano is False


def test_cita_inventada_se_reemplaza_por_la_negativa(monkeypatch):
    _al_agente(monkeypatch, 'Podés devolverlo 3 horas tarde sin cargo [pág. 12].', FRAGMENTOS)
    res = atencion.atender('¿Puedo devolverlo tarde?')
    assert res.texto == citas.NO_ENCONTRADO
    assert res.derivar_a_humano is True
    assert res.fuentes == []
    assert res.historial[-1]['content'] == citas.NO_ENCONTRADO


def test_citar_sin_haber_encontrado_nada_tambien_se_bloquea(monkeypatch):
    _al_agente(monkeypatch, 'Sí, se puede cruzar a Uruguay [pág. 3].', [])
    assert atencion.atender('¿Puedo ir a Uruguay?').texto == citas.NO_ENCONTRADO
