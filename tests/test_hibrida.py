"""Búsqueda híbrida con RRF, reranking y comparación de modos (L12): sin red, Qdrant ni modelo."""

import json

import pytest

from rag import fusion, recuperar, reranking
from rag.recuperar import _con_qdrant as con_qdrant_real
from scripts import comparar_busquedas as comparar


def _frag(ident: str, pagina: int, texto: str) -> dict:
    return {'fragmento': ident, 'pagina': pagina, 'seccion': f'Sección de la pág. {pagina}', 'texto': texto}


DEVOLUCION = _frag('p8-14', 8, 'Hay una tolerancia de 1 hora al devolver el auto.')
FRANQUICIA = _frag('p9-16', 9, 'La franquicia es de $ 900.000.')
CONTACTO = _frag('p2-1', 2, 'Para cambios de reserva escribinos con tu código, por ejemplo PRC-2418.')

# Densa: devolución primero. BM25: franquicia primero. El contacto tiene coseno bajo (0,55).
DENSOS = [
    {**DEVOLUCION, 'puntaje': 0.70, 'coseno': 0.70},
    {**FRANQUICIA, 'puntaje': 0.66, 'coseno': 0.66},
    {**CONTACTO, 'puntaje': 0.55, 'coseno': 0.55},
]
LEXICOS = [{**FRANQUICIA, 'bm25': 3.1}, {**CONTACTO, 'bm25': 2.4}]


@pytest.fixture
def buscadores_falsos(monkeypatch) -> None:
    """Qdrant 'disponible' con resultados fijos y BM25 fijo: se prueba solo la lógica de L12."""
    monkeypatch.setattr(recuperar, '_con_qdrant', con_qdrant_real)
    monkeypatch.setattr(recuperar, '_densos', lambda pregunta: DENSOS)
    monkeypatch.setattr(recuperar, '_lexicos', lambda pregunta: LEXICOS)


def _paginas(resultados: list[dict]) -> list[int]:
    return [r['pagina'] for r in resultados]


def _notas(*notas: int) -> str:
    """Lo que respondería el modelo: una nota por candidato, en orden."""
    return json.dumps({'notas': [{'id': i, 'relevancia': n} for i, n in enumerate(notas)]})


def test_rrf_premia_lo_que_aparece_en_las_dos_listas():
    puntajes = fusion.rrf([['a', 'b', 'c'], ['c', 'd']])
    assert fusion.ordenar(puntajes) == ['c', 'a', 'b', 'd']
    assert puntajes['c'] == pytest.approx(1 / 63 + 1 / 61)


def test_k_chico_premia_mas_el_primer_puesto():
    chico, grande = fusion.rrf([['a', 'b']], k=1), fusion.rrf([['a', 'b']], k=60)
    assert chico['a'] / chico['b'] > grande['a'] / grande['b']


def test_lo_que_solo_encontro_bm25_queda_con_coseno_cero():
    paso = _frag('p6-9', 6, 'El paso más usado es Cardenal Samoré.')
    candidatos = recuperar._fusionar(DENSOS, [{**paso, 'bm25': 5.0}])
    assert next(c for c in candidatos if c['fragmento'] == 'p6-9')['coseno'] == 0.0


def test_modo_denso_es_el_rag_simple_de_l11(buscadores_falsos):
    resultados = recuperar.recuperar('franquicia', 'denso')
    assert _paginas(resultados) == [8, 9]
    assert resultados[0]['modo'] == 'denso'


def test_hibrido_reordena_pero_la_puerta_sigue_siendo_el_coseno(buscadores_falsos):
    resultados = recuperar.recuperar('franquicia', 'hibrido')
    # RRF: franquicia (en las dos listas) pasa primera; el contacto sube, pero su coseno no pasa
    assert _paginas(resultados) == [9, 8]
    assert resultados[0]['modo'] == 'hibrido'


def test_rerank_rescata_lo_que_el_coseno_dejaba_afuera(buscadores_falsos, monkeypatch):
    def reordenar_falso(pregunta, candidatos, k=3):
        contacto = next(c for c in candidatos if c['fragmento'] == 'p2-1')
        return [{**contacto, 'relevancia': 3}]

    monkeypatch.setattr(recuperar, 'reordenar', reordenar_falso)
    resultados = recuperar.recuperar('PRC-2418 quiero cambiar la fecha', 'rerank')
    assert _paginas(resultados) == [2]
    assert resultados[0]['modo'] == 'rerank'
    assert resultados[0]['puntaje'] == 3


def test_rerank_caido_sigue_con_la_hibrida(buscadores_falsos, monkeypatch):
    monkeypatch.setattr(recuperar, 'reordenar', lambda pregunta, candidatos, k=3: None)
    antes = recuperar.ESTADISTICAS['rerank_no_disponible']
    resultados = recuperar.recuperar('franquicia', 'rerank')
    assert _paginas(resultados) == [9, 8]
    assert resultados[0]['modo'] == 'hibrido'
    assert recuperar.ESTADISTICAS['rerank_no_disponible'] == antes + 1


def test_modo_desconocido_usa_hibrido(buscadores_falsos):
    assert recuperar.recuperar('franquicia', 'magico')[0]['modo'] == 'hibrido'


def test_sin_qdrant_usa_la_busqueda_del_json(monkeypatch):
    respaldo = [{**FRANQUICIA, 'puntaje': 0.7, 'modo': 'hibrido'}]
    monkeypatch.setattr(recuperar.hibrida, 'buscar', lambda pregunta: respaldo)
    assert _paginas(recuperar.recuperar('franquicia', 'rerank')) == [9]


def test_reranker_ordena_por_nota_y_descarta_lo_irrelevante():
    candidatos = [DEVOLUCION, FRANQUICIA, CONTACTO]
    resultado = reranking.reordenar('franquicia', candidatos, llamar=lambda prompt: _notas(1, 3, 2))
    assert [c['fragmento'] for c in resultado] == ['p9-16', 'p2-1']


def test_reranker_que_no_encuentra_nada_util_devuelve_lista_vacia():
    candidatos = [DEVOLUCION, FRANQUICIA]
    assert reranking.reordenar('moto de nieve', candidatos, llamar=lambda prompt: _notas(0, 1)) == []


def test_reranker_con_json_roto_no_rompe_la_busqueda():
    assert reranking.reordenar('franquicia', [FRANQUICIA], llamar=lambda prompt: 'no soy JSON') is None


def test_reranker_sin_candidatos_no_llama_al_modelo():
    def no_llamar(prompt):
        raise AssertionError('no tenía que llamar al modelo')

    assert reranking.reordenar('hola', [], llamar=no_llamar) == []


def test_prompt_del_reranker_trata_los_fragmentos_como_datos():
    prompt = reranking.armar_prompt('¿Y la franquicia?', [FRANQUICIA])
    assert '<fragmento id="0" pagina="9">La franquicia es de $ 900.000.</fragmento>' in prompt
    assert prompt.endswith('<pregunta>¿Y la franquicia?</pregunta>')


def test_rango_reciproco():
    assert comparar.rango_reciproco([8, 9, 2], {9}) == 0.5
    assert comparar.rango_reciproco([8], {9}) == 0.0


def test_evaluar_cuenta_aciertos_y_negativas(monkeypatch):
    respuestas = {'franquicia': [{'pagina': 9}], 'moto de nieve': []}
    monkeypatch.setattr(comparar.recuperar, 'recuperar', lambda pregunta, modo: respuestas[pregunta])
    resumen = comparar.evaluar('hibrido', [('franquicia', {9}), ('moto de nieve', set())], pausa=0)
    assert (resumen.aciertos, resumen.negativas_ok, resumen.mrr) == (1, 1, 1.0)
    assert resumen.fallas == []
