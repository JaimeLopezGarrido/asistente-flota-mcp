"""Tokens, caché y costo por conversación (L16).

Cada llamada al modelo devuelve `usage`: tokens de entrada (incluidos los que salieron del caché)
y de salida. Acá se suman por mensaje y se pasan a dólares con los precios de la API paga.

Precios en US$ por millón de tokens, verificados el 2026-12-04 en las páginas oficiales de Gemini
y Groq. En el plan gratis no pagás, pero el número dice cuánto costaría la demo con tráfico real.
Los precios cambian: cuando actualices la tabla, actualizá también la fecha.
"""

import json
import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)

# modelo -> (entrada, entrada leída del caché, salida), en US$ por millón de tokens
PRECIOS: dict[str, tuple[float, float, float]] = {
    'gemini-3.8-flash': (0.75, 0.075, 3.75),  # Google anunció que se duplica el 2027-01-01
    'gemini-3.5-flash-lite': (0.30, 0.03, 2.50),
    'openai/gpt-oss-20b': (0.17, 0.09, 0.36),  # Groq
    'openai/gpt-oss-120b': (0.33, 0.17, 0.71),  # Groq
    'gemma4:e4b': (0.0, 0.0, 0.0),  # Ollama: corre en tu Mac
}
# Un alias -latest cambia de modelo sin que cambie tu código: anotá a cuál suponés que apunta hoy
ALIAS = {'gemini-flash-latest': 'gemini-3.8-flash', 'gemini-flash-lite-latest': 'gemini-3.5-flash-lite'}
CARACTERES_POR_TOKEN = 4  # estimación gruesa; para contar exacto hace falta el tokenizador del modelo
TOKENS_POR_MENSAJE = 4  # lo que suma el formato de chat por cada mensaje (rol y separadores)


@dataclass
class Uso:
    """Tokens de una o varias llamadas. `entrada` incluye los `cacheados`."""

    entrada: int = 0
    cacheados: int = 0
    salida: int = 0
    llamadas: int = 0

    def sumar(self, otro: 'Uso') -> None:
        """Acumula otro uso en este (por ejemplo, el de cada vuelta del agente)."""
        self.entrada += otro.entrada
        self.cacheados += otro.cacheados
        self.salida += otro.salida
        self.llamadas += otro.llamadas

    @property
    def tasa_de_cache(self) -> float:
        """Qué parte de la entrada salió del caché, de 0 a 1."""
        return self.cacheados / self.entrada if self.entrada else 0.0


def uso_de(respuesta: object) -> Uso:
    """El Uso de una respuesta compatible con OpenAI. Lo que el proveedor no informa cuenta 0."""
    usage = getattr(respuesta, 'usage', None)
    detalles = getattr(usage, 'prompt_tokens_details', None)
    return Uso(
        entrada=getattr(usage, 'prompt_tokens', 0) or 0,
        cacheados=getattr(detalles, 'cached_tokens', 0) or 0,
        salida=getattr(usage, 'completion_tokens', 0) or 0,
        llamadas=1,
    )


def precio(modelo: str) -> tuple[float, float, float] | None:
    """Precios del modelo (resolviendo alias), o None si no está en la tabla."""
    return PRECIOS.get(ALIAS.get(modelo, modelo))


def costo_usd(modelo: str, uso: Uso) -> float | None:
    """Lo que costaría el uso en la API paga, o None si el modelo no está en PRECIOS."""
    tabla = precio(modelo)
    if tabla is None:
        log.warning('sin precio para %s: agregalo a PRECIOS en asistente/costos.py', modelo)
        return None
    entrada, cacheada, salida = tabla
    sin_cache = uso.entrada - uso.cacheados
    return (sin_cache * entrada + uso.cacheados * cacheada + uso.salida * salida) / 1_000_000


def describir(modelo: str, uso: Uso) -> str:
    """Una línea para el log: llamadas, tokens, caché y costo."""
    costo = costo_usd(modelo, uso)
    plata = 'sin precio' if costo is None else f'US$ {costo:.5f}'
    return (
        f'{uso.llamadas} llamadas, {uso.entrada} tokens de entrada '
        f'({uso.tasa_de_cache:.0%} del caché), {uso.salida} de salida, {plata}'
    )


def estimar_tokens(mensajes: list[dict]) -> int:
    """Estimación rápida de los tokens de una lista de mensajes, sin librerías ni red."""
    total = 0
    for mensaje in mensajes:
        texto = mensaje.get('content') or ''
        if mensaje.get('tool_calls'):
            texto += json.dumps(mensaje['tool_calls'], ensure_ascii=False)
        total += TOKENS_POR_MENSAJE + len(texto) // CARACTERES_POR_TOKEN
    return total
