"""Reglas para todos los tests: base SQLite temporal y nada de base vectorial real.

Cada test usa su propia base SQLite en una carpeta temporal: nunca toca datos/rentadora.db.
Desde L11, ningún test abre datos/vectorial/ ni llama a Gemini por ese camino: la recuperación
cae a la búsqueda híbrida, que cada test puede reemplazar.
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
    monkeypatch.setattr(recuperar, '_con_qdrant', lambda pregunta: None)
