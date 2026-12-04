"""Aprobación humana de reservas (L15): la bandeja del operador (datos FICTICIOS).

El agente nunca aprueba: deja la reserva 'pendiente_de_aprobacion' (L06) y ahí el flujo queda en
pausa. La pausa vive en la base, no en la memoria del proceso: sobrevive a un reinicio y la retoma
otra persona, en otro proceso, horas después, con python -m scripts.bandeja.

- pendientes(): la bandeja, de la más vieja a la más nueva, con lo justo para decidir.
- decidir(): aprueba o rechaza. Es segura de reintentar: la misma decisión dos veces no cambia
  nada, y una decisión distinta sobre una reserva ya decidida es un conflicto que no cambia nada.
- estado_para_cliente(): lo que ve el cliente con su código de reserva (sin datos personales).

Cada decisión queda en la tabla decisiones (qué, quién, cuándo y por qué): es la auditoría.
"""

import logging
import re
from collections.abc import Callable
from datetime import date
from typing import Literal

from asistente import base as bd

log = logging.getLogger(__name__)

Decision = Literal['aprobar', 'rechazar']
PENDIENTE = 'pendiente_de_aprobacion'
# Cada decisión: (estado que queda en reservas, cómo se anota en decisiones)
_RESULTADO = {'aprobar': ('aprobada', 'aprobada'), 'rechazar': ('cancelada', 'rechazada')}
_CODIGO = re.compile(r'^R-[0-9A-F]{8}$')
_OPERADOR = re.compile(r'^[a-z][a-z0-9_.-]{1,29}$')
MENSAJES = {
    PENDIENTE: (
        'Tu reserva está pendiente de aprobación: una persona del equipo la revisa. '
        'Podés preguntarme cómo va cuando quieras, con tu código.'
    ),
    'aprobada': 'Tu reserva está aprobada. Te esperamos el día del retiro.',
    'cancelada': 'Tu reserva no pudo aprobarse.',
}


class ErrorDeDecision(ValueError):
    """Error esperable: código inválido, reserva inexistente, falta el motivo o hay un conflicto."""


def normalizar_codigo(codigo: str) -> str:
    """' r-3f9a1c2e ' -> 'R-3F9A1C2E', o ErrorDeDecision si no tiene forma de código de reserva."""
    limpio = codigo.strip().upper() if isinstance(codigo, str) else ''
    if not _CODIGO.fullmatch(limpio):
        raise ErrorDeDecision(f'código de reserva inválido {codigo!r}: tiene que ser como R-1A2B3C4D')
    return limpio


class BandejaDeAprobacion:
    """Lo que ve y hace el operador. La base es la fuente de verdad del estado de cada reserva."""

    def __init__(self, hoy: Callable[[], date] = date.today, base: bd.BaseDeDatos | None = None):
        self._hoy = hoy
        self._base = base

    @property
    def base(self) -> bd.BaseDeDatos:
        """La base propia o la del proceso (en los tests, una temporal)."""
        return self._base or bd.obtener()

    def pendientes(self) -> list[dict]:
        """Las reservas que esperan una decisión, la más vieja primero: ninguna queda olvidada."""
        with self.base.conexion() as con:
            filas = con.execute(
                'SELECT r.id AS reserva_id, r.auto_id, a.modelo, r.desde, r.hasta, c.nombre, r.total, '
                'r.creada FROM reservas AS r JOIN autos AS a ON a.id = r.auto_id '
                'JOIN clientes AS c ON c.id = r.cliente_id WHERE r.estado = ? ORDER BY r.creada, r.id',
                (PENDIENTE,),
            ).fetchall()
        return [dict(fila) for fila in filas]

    def decidir(self, reserva_id: str, decision: Decision, operador: str, motivo: str = '') -> dict:
        """Aprueba o rechaza una reserva pendiente. Segura de reintentar."""
        codigo = normalizar_codigo(reserva_id)
        if decision not in _RESULTADO:
            raise ErrorDeDecision(f'decisión desconocida {decision!r}: usá aprobar o rechazar')
        if not _OPERADOR.fullmatch(operador or ''):
            raise ErrorDeDecision('operador: un usuario corto en minúsculas, por ejemplo operador1')
        motivo = (motivo or '').strip()
        if decision == 'rechazar' and not motivo:
            raise ErrorDeDecision('para rechazar hace falta un motivo: el cliente lo va a leer')
        estado_nuevo, anotada = _RESULTADO[decision]
        with self.base.transaccion() as con:
            reserva = con.execute('SELECT estado, desde FROM reservas WHERE id = ?', (codigo,)).fetchone()
            if reserva is None:
                raise ErrorDeDecision(f'no existe la reserva {codigo}')
            if reserva['estado'] == estado_nuevo:
                # Reintento (doble clic, timeout, otra persona): misma decisión, mismo resultado
                previa = con.execute(
                    'SELECT operador FROM decisiones WHERE reserva_id = ?', (codigo,)
                ).fetchone()
                log.info('reserva %s: ya estaba %s, no cambio nada', codigo, estado_nuevo)
                return {
                    'reserva_id': codigo,
                    'estado': estado_nuevo,
                    'operador': previa['operador'] if previa else 'desconocido',
                    'ya_decidida': True,
                }
            if reserva['estado'] != PENDIENTE:
                raise ErrorDeDecision(
                    f'la reserva {codigo} ya está {reserva["estado"]}: no se cambia desde la bandeja'
                )
            if decision == 'aprobar' and date.fromisoformat(reserva['desde']) < self._hoy():
                # Mientras el flujo estaba en pausa el mundo cambió: al reanudar se vuelve a verificar
                raise ErrorDeDecision(f'la fecha de retiro de {codigo} ya pasó: rechazala con un motivo')
            # Compare-and-set: solo cambia si sigue pendiente
            con.execute(
                'UPDATE reservas SET estado = ? WHERE id = ? AND estado = ?',
                (estado_nuevo, codigo, PENDIENTE),
            )
            con.execute(
                'INSERT INTO decisiones (reserva_id, decision, operador, motivo) VALUES (?, ?, ?, ?)',
                (codigo, anotada, operador, motivo),
            )
        log.info('reserva %s %s por %s', codigo, anotada, operador)
        return {'reserva_id': codigo, 'estado': estado_nuevo, 'operador': operador, 'ya_decidida': False}

    def estado_para_cliente(self, reserva_id: str) -> dict:
        """Estado y mensaje para el cliente. Con el código alcanza: sin nombre ni quién decidió."""
        codigo = normalizar_codigo(reserva_id)
        with self.base.conexion() as con:
            fila = con.execute(
                'SELECT r.id AS reserva_id, r.estado, r.auto_id, r.desde, r.hasta, r.total, d.motivo '
                'FROM reservas AS r LEFT JOIN decisiones AS d ON d.reserva_id = r.id WHERE r.id = ?',
                (codigo,),
            ).fetchone()
        if fila is None or fila['estado'] not in MENSAJES:
            raise ErrorDeDecision(f'no encuentro la reserva {codigo}: revisá el código')
        datos = dict(fila)
        motivo = datos.pop('motivo') or ''
        mensaje = MENSAJES[datos['estado']]
        if datos['estado'] == 'cancelada' and motivo:
            mensaje = f'{mensaje} Motivo: {motivo}'
        return {**datos, 'mensaje': mensaje}


BANDEJA = BandejaDeAprobacion()
