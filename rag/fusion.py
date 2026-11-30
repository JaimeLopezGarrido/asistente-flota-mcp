"""Fusión de rankings con RRF (L12): combinar listas de buscadores distintos sin mezclar escalas.

Cada buscador devuelve su lista ordenada (el más relevante primero). RRF no mira los puntajes,
solo la posición: cada id suma 1 / (k + posición) por cada lista donde aparece. Así un coseno
de 0,71 y un BM25 de 8,3 nunca se suman directamente: no están en la misma escala.
"""

K_RRF = 60  # el valor del paper original; un k más chico premia más el primer puesto


def rrf(listas: list[list[str]], k: int = K_RRF) -> dict[str, float]:
    """Puntaje RRF de cada id. Aparecer arriba en varias listas pesa más que en una sola."""
    puntajes: dict[str, float] = {}
    for lista in listas:
        for posicion, ident in enumerate(lista, start=1):
            puntajes[ident] = puntajes.get(ident, 0.0) + 1 / (k + posicion)
    return puntajes


def ordenar(puntajes: dict[str, float]) -> list[str]:
    """Los ids de mayor a menor puntaje RRF (los empates quedan en el orden en que llegaron)."""
    return sorted(puntajes, key=lambda ident: puntajes[ident], reverse=True)
