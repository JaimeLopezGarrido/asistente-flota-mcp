"""Mide tokens, caché y costo de una conversación real con el agente (L16).

Manda unos mensajes fijos, uno por turno, y muestra cuánto entró, cuánto salió del caché y cuánto
costaría en la API paga. Con --romper-cache pone una marca de tiempo al PRINCIPIO del system
prompt, el error clásico, para ver cómo se cae el caché.

Uso:
    python -m scripts.medir_costos
    python -m scripts.medir_costos --romper-cache
    python -m scripts.medir_costos --proveedores groq_grande
"""

import argparse
import logging
import sys
import time

from dotenv import load_dotenv

from asistente import agente
from asistente.costos import Uso, costo_usd, describir
from asistente.llm import SinProveedorError

MENSAJES = (
    'Hola, ¿tienen SUV libres del 10 al 14 de enero?',
    '¿Y cuánto sale la más barata en esas fechas?',
    '¿Puedo llevar a mi perro en el auto?',
)
_ORIGINAL = agente.cargar_instrucciones


def _con_marca_al_principio(*args, **kwargs) -> str:
    """El error clásico: algo que cambia en cada mensaje ANTES de lo que no cambia."""
    return f'Marca de tiempo: {time.time_ns()}\n\n' + _ORIGINAL(*args, **kwargs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Tokens, caché y costo de una conversación')
    parser.add_argument('--proveedores', default='groq', help='orden de proveedores (por defecto groq)')
    parser.add_argument('--pausa', type=float, default=8, help='segundos entre mensajes')
    parser.add_argument('--romper-cache', action='store_true', help='marca de tiempo al principio')
    args = parser.parse_args(argv)

    load_dotenv('.env')
    logging.basicConfig(level=logging.WARNING, format='%(levelname)s %(name)s: %(message)s')
    if args.romper_cache:
        agente.cargar_instrucciones = _con_marca_al_principio
    proveedores = args.proveedores.split(',')

    modo = 'CACHÉ ROTO A PROPÓSITO' if args.romper_cache else 'prompt ordenado'
    print(f'Medición ({modo}), proveedores: {args.proveedores}')
    print('turno  llamadas  entrada  del caché  salida  US$ (API paga)')
    total, modelo, historial = Uso(), '', []
    for turno, mensaje in enumerate(MENSAJES, start=1):
        if turno > 1:
            time.sleep(args.pausa)
        try:
            res = agente.conversar(mensaje, historial=historial, proveedores=proveedores)
        except SinProveedorError as e:
            print(f'ERROR en el turno {turno}: {e}')
            return 1
        historial, modelo, uso = res.historial, res.modelo, res.uso
        total.sumar(uso)
        costo = costo_usd(modelo, uso) or 0.0
        numeros = f'{turno:>5}{uso.llamadas:>10}{uso.entrada:>9}{uso.cacheados:>11}{uso.salida:>8}'
        print(f'{numeros}{costo:>12.5f}')
    print()
    print(f'Modelo: {modelo}')
    print(f'Total: {describir(modelo, total)}')
    por_conversacion = costo_usd(modelo, total)
    if por_conversacion:
        print(f'1.000 conversaciones como esta: US$ {1000 * por_conversacion:.2f} en la API paga')
    return 0


if __name__ == '__main__':
    sys.exit(main())
