"""Recuperación para el agente (L11 y L12): híbrida con Qdrant y BM25, y reranking opcional.

Modos (RAG_MODO en .env; por defecto hibrido):
- denso: solo Qdrant con umbral de coseno (el RAG simple de L11).
- bm25: solo palabras exactas. Sirve para comparar, no para el agente.
- hibrido: Qdrant y BM25 fusionados con RRF. La puerta de evidencia sigue siendo el coseno.
- rerank: hibrido y después un LLM reordena los candidatos y descarta los que no responden.
Sin Qdrant (Vercel, CI) se usa la búsqueda híbrida del JSON (rag/buscar.py), como en L11.

Uso (la pregunta, siempre entre comillas):
    python -m rag.recuperar '¿Entregan el auto en el hotel?'
    python -m rag.recuperar --modo rerank 'perdí la llave del auto'
"""

import argparse
import logging
import os
import sys
import threading
from collections import Counter
from functools import lru_cache

from rag import buscar as hibrida
from rag.embeddings import MODELO, vectorizar
from rag.fusion import rrf
from rag.reranking import reordenar

K = 3
CANDIDATOS = 10  # cuántos trae cada buscador en el primer paso (barato y amplio)
CANDIDATOS_RERANK = 8  # cuántos de la fusión lee el reranker (caro y preciso)
MINIMO = hibrida.MINIMO_SENTIDO  # la misma puerta de evidencia de L11: coseno 0,62
MODOS = ('denso', 'bm25', 'hibrido', 'rerank')
ESTADISTICAS: Counter[str] = Counter()  # cuántas veces el reranker no estuvo disponible
_CANDADO = threading.Lock()  # Qdrant local: un solo cliente por carpeta y una consulta a la vez
_VECTORES: dict[str, list[float]] = {}  # el vector de cada pregunta, para no pedirlo dos veces

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _cliente():
    """El cliente de Qdrant local, abierto una sola vez por proceso. None si no se puede usar."""
    try:
        from rag import vectorial
    except ImportError:
        log.info('sin qdrant-client: uso la búsqueda híbrida del JSON')
        return None
    if not vectorial.CARPETA.exists():
        log.info('la base vectorial no está indexada: uso la búsqueda híbrida del JSON')
        return None
    try:
        cliente = vectorial.abrir()
        if cliente.collection_exists(vectorial.COLECCION):
            return cliente
        cliente.close()
    except Exception as e:  # noqa: BLE001 (carpeta tomada por otro proceso o dañada: sigo sin Qdrant)
        log.warning('no pude abrir la base vectorial (%s): uso la búsqueda híbrida del JSON', e)
    return None


def qdrant_disponible() -> bool:
    """True si la base vectorial local está lista (la comparación de modos la necesita)."""
    with _CANDADO:
        return _cliente() is not None


def _vector(pregunta: str) -> list[float] | None:
    """El embedding de la pregunta, una sola vez por pregunta (todos los modos usan el mismo)."""
    if pregunta not in _VECTORES:
        vectores = vectorizar([pregunta], 'RETRIEVAL_QUERY')
        if not vectores:
            return None
        _VECTORES[pregunta] = vectores[0]
    return _VECTORES[pregunta]


def _densos(pregunta: str) -> list[dict] | None:
    """Primer paso, por significado: los CANDIDATOS más parecidos de Qdrant, sin umbral.

    None = Qdrant no disponible (no instalado, sin indexar, sin embedding u otro modelo).
    """
    with _CANDADO:
        cliente = _cliente()
    if cliente is None:
        return None
    vector = _vector(pregunta)
    if vector is None:
        return None
    from rag import vectorial

    with _CANDADO:
        resultados = vectorial.buscar(cliente, vector, k=CANDIDATOS)
    if any(r.get('modelo') != MODELO for r in resultados):
        log.warning('la base vectorial se indexó con otro modelo de embeddings: reindexá')
        return None
    return [{**r, 'coseno': r['puntaje']} for r in resultados]


def _lexicos(pregunta: str) -> list[dict]:
    """Primer paso, por palabras exactas: los CANDIDATOS con más BM25 (si comparten alguna)."""
    indice = hibrida.cargar()
    puntajes = hibrida.puntajes_bm25(pregunta, indice)
    orden = sorted(range(len(puntajes)), key=lambda i: puntajes[i], reverse=True)
    salida = []
    for i in orden[:CANDIDATOS]:
        if puntajes[i] <= 0:
            break
        f = indice['fragmentos'][i]
        salida.append(
            {
                'fragmento': f['id'],
                'pagina': f['pagina'],
                'seccion': f['seccion'],
                'texto': f['texto'],
                'bm25': puntajes[i],
            }
        )
    return salida


def _fusionar(densos: list[dict], lexicos: list[dict]) -> list[dict]:
    """Une las dos listas con RRF. Un candidato que solo encontró BM25 queda con coseno 0."""
    por_id = {r['fragmento']: {**r, 'coseno': 0.0} for r in lexicos}
    for r in densos:
        por_id[r['fragmento']] = {**por_id.get(r['fragmento'], {}), **r}
    puntajes = rrf([[r['fragmento'] for r in densos], [r['fragmento'] for r in lexicos]])
    candidatos = [{**c, 'rrf': puntajes[ident]} for ident, c in por_id.items()]
    return sorted(candidatos, key=lambda c: c['rrf'], reverse=True)


def _salida(resultados: list[dict], campo: str, modo: str) -> list[dict]:
    """El formato que esperan las citas y el agente: página, sección, texto, puntaje y modo."""
    return [
        {
            'fragmento': r['fragmento'],
            'pagina': r['pagina'],
            'seccion': r['seccion'],
            'texto': r['texto'],
            'puntaje': round(float(r[campo]), 4),
            'modo': modo,
        }
        for r in resultados
    ]


def _con_qdrant(pregunta: str, modo: str) -> list[dict] | None:
    """Los modos que usan la base vectorial. None = Qdrant no disponible (se usa el respaldo)."""
    densos = _densos(pregunta)
    if densos is None:
        return None
    if modo == 'denso':
        return _salida([r for r in densos if r['coseno'] >= MINIMO][:K], 'coseno', 'denso')
    candidatos = _fusionar(densos, _lexicos(pregunta))
    if modo == 'rerank':
        reordenados = reordenar(pregunta, candidatos[:CANDIDATOS_RERANK], k=K)
        if reordenados is not None:
            return _salida(reordenados, 'relevancia', 'rerank')
        ESTADISTICAS['rerank_no_disponible'] += 1
        log.warning('reranker no disponible: sigo con la búsqueda híbrida')
    con_evidencia = [c for c in candidatos if c['coseno'] >= MINIMO][:K]
    return _salida(con_evidencia, 'rrf', 'hibrido')


def _modo(modo: str | None) -> str:
    elegido = (modo or os.environ.get('RAG_MODO') or 'hibrido').strip().lower()
    if elegido not in MODOS:
        log.warning('modo de recuperación desconocido (%s): uso hibrido', elegido)
        return 'hibrido'
    return elegido


def recuperar(pregunta: str, modo: str | None = None) -> list[dict]:
    """Hasta K fragmentos con página, sección, texto, puntaje y modo. [] = no hay evidencia."""
    modo = _modo(modo)
    if modo == 'bm25':
        resultados = _salida(_lexicos(pregunta)[:K], 'bm25', 'bm25')
    else:
        resultados = _con_qdrant(pregunta, modo)
        if resultados is None:
            resultados = hibrida.buscar(pregunta)
    etiqueta = resultados[0].get('modo', '?') if resultados else 'sin evidencia'
    log.info('recuperación (%s): %d fragmentos (%s)', modo, len(resultados), etiqueta)
    return resultados


def main() -> int:
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.WARNING, format='%(levelname)s %(name)s: %(message)s')
    parser = argparse.ArgumentParser(description='Lo que recibe el agente cuando busca en el manual')
    parser.add_argument('pregunta', nargs='*', help='la pregunta del cliente, entre comillas')
    parser.add_argument('--modo', choices=MODOS, help='por defecto, RAG_MODO de .env o hibrido')
    args = parser.parse_args()
    pregunta = ' '.join(args.pregunta) or '¿qué hago si pincho una goma?'
    resultados = recuperar(pregunta, args.modo)
    print(f'Pregunta: {pregunta}')
    if not resultados:
        print('Sin evidencia: el asistente tiene que decir que no lo encuentra en el manual.')
    for r in resultados:
        modo, puntaje = r.get('modo', '?'), r['puntaje']
        print(f'[pág. {r["pagina"]}] {puntaje:g} ({modo}) {r["seccion"]}: {r["texto"][:90]}...')
    return 0


if __name__ == '__main__':
    sys.exit(main())
