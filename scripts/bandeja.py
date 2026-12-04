"""Bandeja del operador (L15): ver las reservas pendientes y aprobarlas o rechazarlas.

Uso:
    python -m scripts.bandeja                                   # lista las pendientes
    python -m scripts.bandeja aprobar R-1A2B3C4D
    python -m scripts.bandeja rechazar R-1A2B3C4D --motivo 'El auto entra a service'
    python -m scripts.bandeja estado R-1A2B3C4D                 # lo que ve el cliente

Quién decide: --operador o la variable OPERADOR del .env. Queda anotado en la tabla decisiones.
Repetir un comando es seguro: la misma decisión dos veces no cambia nada.
"""

import argparse
import os
import sys

from dotenv import load_dotenv

from asistente.aprobaciones import BANDEJA, ErrorDeDecision


def _decir(texto: str, *, error: bool = False) -> None:
    """La salida de un comando es para la persona que lo corre: va a la terminal, no al log."""
    (sys.stderr if error else sys.stdout).write(texto + '\n')


def _pesos(monto: int) -> str:
    return '$ ' + f'{monto:,}'.replace(',', '.')


def _mostrar_pendientes() -> None:
    pendientes = BANDEJA.pendientes()
    if not pendientes:
        _decir('No hay reservas pendientes. Todo al día.')
        return
    _decir(f'{len(pendientes)} reserva(s) esperando una decisión, la más vieja primero:')
    for r in pendientes:
        _decir(
            f'  {r["reserva_id"]}  {r["auto_id"]} {r["modelo"]:<22} {r["desde"]} a {r["hasta"]}  '
            f'{_pesos(r["total"]):>11}  {r["nombre"]}  (pedida el {r["creada"]} UTC)'
        )


def main(argv: list[str] | None = None) -> int:
    """Devuelve 0 si salió bien y 1 si la decisión no se pudo tomar."""
    load_dotenv()
    parser = argparse.ArgumentParser(description='Bandeja del operador: reservas pendientes.')
    parser.add_argument(
        'accion',
        nargs='?',
        choices=['aprobar', 'rechazar', 'estado'],
        help='sin acción: lista las pendientes',
    )
    parser.add_argument('reserva_id', nargs='?', help='código de la reserva, por ejemplo R-1A2B3C4D')
    parser.add_argument('--motivo', default='', help='obligatorio para rechazar: el cliente lo lee')
    parser.add_argument(
        '--operador',
        default=os.environ.get('OPERADOR', ''),
        help='quién decide (por defecto, la variable OPERADOR del .env)',
    )
    args = parser.parse_args(argv)
    if args.accion is None:
        _mostrar_pendientes()
        return 0
    if not args.reserva_id:
        parser.error('falta el código de la reserva, por ejemplo R-1A2B3C4D')
    try:
        if args.accion == 'estado':
            r = BANDEJA.estado_para_cliente(args.reserva_id)
            _decir(f'{r["reserva_id"]}: {r["estado"]}. Lo que ve el cliente: {r["mensaje"]}')
            return 0
        r = BANDEJA.decidir(args.reserva_id, args.accion, args.operador, args.motivo)
    except ErrorDeDecision as e:
        _decir(f'No se pudo: {e}', error=True)
        return 1
    if r['ya_decidida']:
        _decir(f'{r["reserva_id"]} ya estaba {r["estado"]} (decidió {r["operador"]}): no cambié nada.')
    else:
        _decir(f'{r["reserva_id"]} -> {r["estado"]} (decidió {r["operador"]}).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
