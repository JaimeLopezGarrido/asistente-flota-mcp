"""Citas del manual (L11): evidencia citable, verificación de citas y negativa sin evidencia.

Tres barandas, en código y no solo en el prompt:
1. buscar_manual devuelve cada fragmento con su cita lista para copiar: [pág. N].
2. Sin evidencia, el resultado lo dice explícito (encontrado false) y pide no responder de memoria.
3. Después de responder, cada página citada tiene que estar entre las recuperadas en ese turno;
   si no, la respuesta no se muestra y se reemplaza por una negativa honesta.
"""

import re
from dataclasses import dataclass, field

# [pág. 7], (pág 7), págs. 9 y 10, pag. 3, 4. «La página 7» no cuenta: no es una cita
CITA = re.compile(r'p[áa]gs?\.?\s*(\d+(?:\s*(?:,|y|-)\s*\d+)*)', re.IGNORECASE)

NO_ENCONTRADO = (
    'No encontré eso en el manual de la rentadora y prefiero no adivinar. '
    'Si querés, lo pasás con una persona del equipo y te responde por este mismo chat.'
)
AVISO_SIN_EVIDENCIA = (
    'El manual no tiene nada sobre esto. No respondas de memoria: decí que no lo encontrás '
    'en el manual y ofrecé que lo vea una persona del equipo.'
)
INSTRUCCION = (
    'Respondé solo con lo que dicen estos fragmentos y poné la cita de cada dato al final de '
    'la oración, copiada del campo cita. Si no responden la pregunta, decí que no lo encontrás.'
)


@dataclass
class Revision:
    """Resultado de comparar las citas de una respuesta con lo que se recuperó."""

    citadas: set[int] = field(default_factory=set)
    validas: set[int] = field(default_factory=set)
    inventadas: set[int] = field(default_factory=set)

    @property
    def ok(self) -> bool:
        return not self.inventadas


def paginas_citadas(texto: str) -> set[int]:
    """Los números de página que cita la respuesta, en cualquiera de los formatos de CITA."""
    return {int(n) for grupo in CITA.findall(texto) for n in re.findall(r'\d+', grupo)}


def verificar(texto: str, fragmentos: list[dict]) -> Revision:
    """Una página citada que no está entre las recuperadas es una cita inventada."""
    citadas = paginas_citadas(texto)
    recuperadas = {f['pagina'] for f in fragmentos}
    return Revision(citadas, citadas & recuperadas, citadas - recuperadas)


def evidencia(fragmentos: list[dict]) -> dict:
    """Lo que ve el modelo después de buscar_manual: fragmentos con su cita, o una negativa explícita."""
    if not fragmentos:
        return {'encontrado': False, 'fragmentos': [], 'aviso': AVISO_SIN_EVIDENCIA}
    return {
        'encontrado': True,
        'instruccion': INSTRUCCION,
        'fragmentos': [
            {
                'cita': f'[pág. {f["pagina"]}]',
                'pagina': f['pagina'],
                'seccion': f.get('seccion', ''),
                'texto': f['texto'],
            }
            for f in fragmentos
        ],
    }
