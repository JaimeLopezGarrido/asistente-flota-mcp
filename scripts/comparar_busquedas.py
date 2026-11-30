"""Comparar el RAG simple (denso) contra BM25, la búsqueda híbrida y el reranking (L12).

Corre las mismas preguntas con cada modo y muestra acierto@3, MRR, negativas correctas y tiempo.
Necesita la base vectorial (python -m rag.vectorial --indexar) y GEMINI_API_KEY en .env.
Es una comparación rápida para decidir el modo por defecto; la evaluación en serio es L13.

Uso:
    python -m scripts.comparar_busquedas
    python -m scripts.comparar_busquedas --modos denso hibrido --detalle
"""

import argparse
import logging
import sys
import time
from dataclasses import dataclass, field

from dotenv import load_dotenv

from rag import recuperar

# (pregunta como la escribiría un cliente, páginas del manual que la responden).
# Un conjunto vacío = no está en el manual: lo correcto es no traer nada.
PREGUNTAS: list[tuple[str, set[int]]] = [
    ('Se me reventó una goma en la ruta, ¿quién paga el arreglo?', {7}),
    ('¿Cuánto me cobran si devuelvo el auto con medio tanque?', {8}),
    ('¿Qué es la franquicia y de cuánto es?', {9}),
    ('Perdí la llave del auto, ¿cuánto sale?', {9}),
    ('¿Puedo ir a Osorno con el auto?', {6}),
    ('Cardenal Samoré', {6}),
    ('Tengo 22 años, ¿me alquilan igual?', {3}),
    ('¿Me llevan el auto al hotel?', {11}),
    ('¿Cuándo me liberan la garantía de la tarjeta?', {10}),
    ('PRC-2418 quiero cambiar la fecha', {2}),
    ('El auto no arranca y es domingo, ¿a quién llamo?', {2, 7}),
    ('¿Hay que poner cadenas en invierno?', {5}),
    ('Me llegó una fotomulta de cuando tenía el auto', {7}),
    ('¿Cuánto sale la sillita para el bebé?', {4}),
    ('¿Se puede fumar adentro?', {11}),
    ('¿Alquilan motos de nieve?', set()),
    ('¿Cuál es el horario de los medios de elevación del cerro Catedral?', set()),
    ('¿Tienen autos eléctricos con cargador?', set()),
]


@dataclass
class Resumen:
    modo: str
    con_respuesta: int = 0
    aciertos: int = 0
    suma_rr: float = 0.0
    sin_respuesta: int = 0
    negativas_ok: int = 0
    segundos: float = 0.0
    fallas: list[str] = field(default_factory=list)

    @property
    def mrr(self) -> float:
        return self.suma_rr / self.con_respuesta if self.con_respuesta else 0.0


def rango_reciproco(paginas: list[int], esperadas: set[int]) -> float:
    """1 si la primera página traída responde, 1/2 si es la segunda... 0 si no hay ninguna."""
    for posicion, pagina in enumerate(paginas, start=1):
        if pagina in esperadas:
            return 1 / posicion
    return 0.0


def evaluar(modo: str, preguntas: list[tuple[str, set[int]]], pausa: float) -> Resumen:
    """Corre todas las preguntas con un modo y junta las métricas y las fallas."""
    resumen = Resumen(modo)
    for pregunta, esperadas in preguntas:
        inicio = time.perf_counter()
        paginas = [r['pagina'] for r in recuperar.recuperar(pregunta, modo)]
        resumen.segundos += time.perf_counter() - inicio
        if esperadas:
            resumen.con_respuesta += 1
            rr = rango_reciproco(paginas, esperadas)
            resumen.suma_rr += rr
            if rr:
                resumen.aciertos += 1
            else:
                resumen.fallas.append(f'{pregunta} -> {paginas or "nada"} (esperaba {sorted(esperadas)})')
        else:
            resumen.sin_respuesta += 1
            if paginas:
                resumen.fallas.append(f'{pregunta} -> {paginas} (no está en el manual)')
            else:
                resumen.negativas_ok += 1
        if pausa and modo == 'rerank':
            time.sleep(pausa)  # el plan gratis de Gemini limita los pedidos por minuto
    return resumen


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.ERROR, format='%(levelname)s %(name)s: %(message)s')
    parser = argparse.ArgumentParser(description='Comparar modos de recuperación con un set de preguntas')
    parser.add_argument('--modos', nargs='+', choices=recuperar.MODOS, default=list(recuperar.MODOS))
    parser.add_argument('--pausa', type=float, default=4.0, help='segundos entre preguntas en rerank')
    parser.add_argument('--detalle', action='store_true', help='mostrar qué preguntas falló cada modo')
    args = parser.parse_args()

    if not recuperar.qdrant_disponible():
        print('Qdrant no está disponible: corré python -m rag.vectorial --indexar (y cerrá el chat).')
        return 1
    fuera = sum(1 for _, esperadas in PREGUNTAS if not esperadas)
    print(f'{len(PREGUNTAS)} preguntas ({fuera} fuera del manual)')
    print()
    print(f'{"modo":<9} {"acierto@3":>10} {"MRR":>6} {"negativas ok":>13} {"ms/pregunta":>12}')
    resumenes = []
    for modo in args.modos:
        r = evaluar(modo, PREGUNTAS, args.pausa)
        resumenes.append(r)
        aciertos = f'{r.aciertos}/{r.con_respuesta}'
        negativas = f'{r.negativas_ok}/{r.sin_respuesta}'
        ms = 1000 * r.segundos / len(PREGUNTAS)
        print(f'{modo:<9} {aciertos:>10} {r.mrr:>6.2f} {negativas:>13} {ms:>12.0f}')
    caidas = recuperar.ESTADISTICAS['rerank_no_disponible']
    if caidas:
        print()
        print(f'Ojo: el reranker no respondió {caidas} veces (se contaron con la híbrida).')
    if args.detalle:
        for r in resumenes:
            print()
            print(f'{r.modo}: {len(r.fallas)} fallas')
            for falla in r.fallas:
                print(f'  - {falla}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
