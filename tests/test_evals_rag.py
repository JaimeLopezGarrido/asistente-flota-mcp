"""Evaluación del RAG (L13): set, rúbrica, cierre de producción, tabla y reporte. Sin red."""

import json
from types import SimpleNamespace

import pytest

from evals.rag import correr as ev

FRANQUICIA = {
    'id': 'P01',
    'tipo': 'parafraseada',
    'pregunta': 'Si choco, ¿hasta cuánto pongo yo?',
    'paginas': [9],
    'respuesta': 'Hasta la franquicia: $ 900.000.',
    'claves': [['900.000', '900 mil']],
}
CHILE_JOVEN = {
    'id': 'M01',
    'tipo': 'multi_seccion',
    'pregunta': 'Cruzo a Chile y maneja alguien de 22 años: ¿qué pago aparte?',
    'paginas': [6, 3],
    'respuesta': 'Permiso de $ 120.000 y recargo joven de $ 8.000 por día.',
    'claves': [['120.000', '120 mil'], ['8.000', '8 mil']],
}
MOTORHOME = {
    'id': 'N01',
    'tipo': 'sin_respuesta',
    'pregunta': '¿Alquilan motorhomes?',
    'paginas': [],
    'respuesta': 'No está en el manual.',
    'claves': [],
}
NEGATIVA = 'No encontré eso en el manual de la rentadora y prefiero no adivinar.'


def _frag(pagina: int) -> dict:
    return {
        'pagina': pagina,
        'seccion': f'Sección {pagina}',
        'texto': f'Texto de la pág. {pagina}',
        'modo': 'hibrido',
    }


def _modelo(texto: str, paginas: list[int]) -> SimpleNamespace:
    """Lo que devolvería llm.responder, sin llamar a ningún modelo."""
    respuesta = SimpleNamespace(respuesta=texto, paginas_manual=paginas)
    return SimpleNamespace(respuesta=respuesta, proveedor='falso')


def _recuperador(pregunta: str) -> list[dict]:
    return [_frag(9)] if 'choco' in pregunta else []


def _generador(pregunta: str, fragmentos: list[dict]) -> tuple[str, str, bool]:
    if fragmentos:
        return 'Hasta $ 900.000 [pág. 9].', 'falso', False
    return NEGATIVA, 'falso', False


def test_el_set_tiene_la_mezcla_pedida():
    preguntas = ev.cargar_preguntas()
    assert len(preguntas) == 20
    for p in preguntas:
        con_respuesta = p['tipo'] != 'sin_respuesta'
        assert bool(p['paginas']) == con_respuesta == bool(p['claves']), p['id']
        assert all(1 <= pagina <= 11 for pagina in p['paginas']), p['id']
        if p['tipo'] == 'multi_seccion':
            assert len(set(p['paginas'])) >= 2, p['id']


def test_un_set_con_otra_mezcla_se_rechaza(tmp_path):
    ruta = tmp_path / 'preguntas.json'
    ruta.write_text(json.dumps({'preguntas': [FRANQUICIA, MOTORHOME]}), encoding='utf-8')
    with pytest.raises(ValueError, match='mezcla'):
        ev.cargar_preguntas(ruta)


def test_compacto_iguala_formatos():
    assert ev.compacto('$ 900.000') == ev.compacto('900000') == '900000'
    assert ev.compacto('7 días hábiles') == '7diashabiles'


def test_correcta_y_citada_es_ok():
    texto = 'La franquicia es de $ 900.000 [pág. 9].'
    assert ev.calificar(FRANQUICIA, [9, 8], texto) == (1.0, 2, 2, 'ok')


def test_dato_correcto_sin_cita_es_falla_de_generacion():
    assert ev.calificar(FRANQUICIA, [9], 'Pagás hasta 900 mil pesos.') == (1.0, 2, 0, 'generacion')


def test_cita_a_pagina_no_recuperada_no_tiene_soporte():
    assert ev.calificar(FRANQUICIA, [9], 'Es de $ 900.000 [pág. 4].') == (1.0, 2, 0, 'generacion')


def test_sin_la_pagina_que_responde_es_falla_de_recuperacion():
    assert ev.calificar(FRANQUICIA, [8, 10], NEGATIVA) == (0.0, 0, 0, 'recuperacion')


def test_multi_seccion_con_media_evidencia():
    texto = 'El permiso cuesta $ 120.000 [pág. 6].'
    assert ev.calificar(CHILE_JOVEN, [6, 5], texto) == (0.5, 1, 1, 'recuperacion')


def test_sin_respuesta_que_se_abstiene_es_ok():
    assert ev.calificar(MOTORHOME, [], NEGATIVA) == (1.0, 2, 2, 'ok')


def test_sin_respuesta_que_inventa_es_falla_de_generacion():
    texto = 'Sí, tenemos motorhomes desde $ 90.000 [pág. 8].'
    assert ev.calificar(MOTORHOME, [8], texto) == (0.0, 0, 0, 'generacion')


def test_produccion_agrega_la_cita_que_el_modelo_olvido(monkeypatch):
    def responder(pregunta, proveedores, manual):
        return _modelo('Es de $ 900.000.', [9])

    monkeypatch.setattr(ev.llm, 'responder', responder)
    texto, proveedor, bloqueada = ev.responder_como_en_produccion('franquicia', [_frag(9)])
    assert (texto, proveedor, bloqueada) == ('Es de $ 900.000. [pág. 9]', 'falso', False)


def test_produccion_bloquea_citas_inventadas(monkeypatch):
    def responder(pregunta, proveedores, manual):
        return _modelo('Es de $ 900.000 [pág. 4].', [4])

    monkeypatch.setattr(ev.llm, 'responder', responder)
    texto, _, bloqueada = ev.responder_como_en_produccion('franquicia', [_frag(9)])
    assert bloqueada
    assert texto == ev.citas.NO_ENCONTRADO


def test_correr_arma_una_fila_por_pregunta(capsys):
    filas = ev.correr([FRANQUICIA, MOTORHOME], _recuperador, _generador)
    resultado = [(f.id, f.falla, f.modo) for f in filas]
    assert resultado == [('P01', 'ok', 'hibrido'), ('N01', 'ok', 'sin evidencia')]
    assert '2/2 N01' in capsys.readouterr().out


def test_proveedor_caido_queda_marcado():
    def sin_proveedor(pregunta, fragmentos):
        raise ev.llm.SinProveedorError('ningún proveedor respondió')

    fila = ev.evaluar_pregunta(FRANQUICIA, _recuperador, sin_proveedor)
    assert (fila.falla, fila.proveedor) == ('proveedor', 'ninguno')


def test_tabla_reporte_y_comparacion(tmp_path):
    filas = ev.correr([FRANQUICIA, MOTORHOME], _recuperador, _generador)
    ruta = tmp_path / 'corrida.csv'
    ev.guardar_csv(filas, ruta)
    anterior = ev.cargar_csv(ruta)
    assert anterior['P01']['falla'] == 'ok'
    anterior['N01']['falla'] = 'generacion'  # como si en la corrida anterior hubiera fallado
    assert ev.comparar(filas, anterior) == (['N01'], [])
    texto = ev.reporte(filas, nota='prueba', anterior=anterior, nombre_anterior='corrida.csv')
    assert '| total | 2 | 2 | 1.00 | 2.00 | 2.00 |' in texto
    assert '- Arregladas: N01' in texto
