"""Reglas para todos los tests: base SQLite temporal y nada de base vectorial ni reranker reales.

Cada test usa su propia base SQLite en una carpeta temporal: nunca toca datos/rentadora.db.
Desde L11, ningún test abre datos/vectorial/ ni llama a Gemini por ese camino: la recuperación
cae a la búsqueda híbrida del JSON, que cada test puede reemplazar. Desde L12, ningún test llama
al reranker real y se ignora el RAG_MODO del .env.
"""

import pytest

from asistente import base as bd
from rag import recuperar


@pytest.fixture(autouse=True)
def base_temporal(tmp_path, monkeypatch) -> bd.BaseDeDatos:
    """autouse: se aplica sola a todos los tests, sin pedirla como argumento."""
    nueva = bd.BaseDeDatos(tmp_path / 'prueba.db')
    monkeypatch.setattr(bd, '_actual', nueva)
    return nueva


@pytest.fixture(autouse=True)
def sin_qdrant_real(monkeypatch) -> None:
    """autouse: Qdrant 'no disponible' en todos los tests; el que lo necesite lo reemplaza."""
    monkeypatch.delenv('RAG_MODO', raising=False)
    monkeypatch.setattr(recuperar, '_con_qdrant', lambda pregunta, modo: None)


@pytest.fixture(autouse=True)
def sin_reranker_real(monkeypatch) -> None:
    """autouse: si un test llega al reranker real sin reemplazarlo, falla rápido y sin red."""

    def no_llamar(*args, **kwargs):
        raise AssertionError('un test intentó llamar al reranker real')

    monkeypatch.setattr(recuperar, 'reordenar', no_llamar)
