"""Recuperación para el agente (L11): Qdrant local si está listo; si no, la búsqueda híbrida.

- En tu Mac, con la base indexada (python -m rag.vectorial --indexar), usa Qdrant con umbral.
- En la demo de Vercel no hay qdrant-client (ADR 0013): usa rag/buscar.py, como hasta ahora.
- Si Qdrant devuelve [] no se cae a la híbrida: [] significa que no hay evidencia.

Uso (la pregunta, siempre entre comillas):
    python -m rag.recuperar '¿Entregan el auto en el hotel?'
"""

import logging
import sys
import threading
from functools import lru_cache

from rag import buscar as hibrida
from rag.embeddings import MODELO, vectorizar

K = 3
MINIMO = hibrida.MINIMO_SENTIDO  # el mismo umbral de relevancia que la búsqueda híbrida
_CANDADO = threading.Lock()  # Qdrant local: un solo cliente por carpeta y una consulta a la vez

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _cliente():
    """El cliente de Qdrant local, abierto una sola vez por proceso. None si no se puede usar."""
    try:
        from rag import vectorial
    except ImportError:
        log.info('sin qdrant-client: uso la búsqueda híbrida')
        return None
    if not vectorial.CARPETA.exists():
        log.info('la base vectorial no está indexada: uso la búsqueda híbrida')
        return None
    try:
        cliente = vectorial.abrir()
        if cliente.collection_exists(vectorial.COLECCION):
            return cliente
        cliente.close()
    except Exception as e:  # noqa: BLE001 (carpeta tomada por otro proceso o dañada: sigo sin Qdrant)
        log.warning('no pude abrir la base vectorial (%s): uso la búsqueda híbrida', e)
    return None


def _con_qdrant(pregunta: str) -> list[dict] | None:
    """Top-K de Qdrant con umbral. None = Qdrant no disponible (entonces se usa la híbrida)."""
    with _CANDADO:
        cliente = _cliente()
    if cliente is None:
        return None
    vectores = vectorizar([pregunta], 'RETRIEVAL_QUERY')
    if not vectores:
        return None
    from rag import vectorial

    with _CANDADO:
        resultados = vectorial.buscar(cliente, vectores[0], k=K, minimo=MINIMO)
    if any(r.get('modelo') != MODELO for r in resultados):
        log.warning('la base vectorial se indexó con otro modelo de embeddings: reindexá')
        return None
    return [{**r, 'modo': 'qdrant'} for r in resultados]


def recuperar(pregunta: str) -> list[dict]:
    """Hasta K fragmentos con página, sección, texto, puntaje y modo. [] = no hay evidencia."""
    resultados = _con_qdrant(pregunta)
    if resultados is None:
        resultados = hibrida.buscar(pregunta)
    modo = resultados[0].get('modo', '?') if resultados else 'sin evidencia'
    log.info('recuperación: %d fragmentos (%s)', len(resultados), modo)
    return resultados


def main() -> int:
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.WARNING, format='%(levelname)s %(name)s: %(message)s')
    pregunta = ' '.join(sys.argv[1:]) or '¿qué hago si pincho una goma?'
    resultados = recuperar(pregunta)
    print(f'Pregunta: {pregunta}')
    if not resultados:
        print('Sin evidencia: el asistente tiene que decir que no lo encuentra en el manual.')
    for r in resultados:
        modo, puntaje = r.get('modo', '?'), r['puntaje']
        print(f'[pág. {r["pagina"]}] {puntaje:.3f} ({modo}) {r["seccion"]}: {r["texto"][:100]}…')
    return 0


if __name__ == '__main__':
    sys.exit(main())
