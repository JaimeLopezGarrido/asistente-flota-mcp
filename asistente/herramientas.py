"""Herramientas del asistente sobre la base (asistente/base.py) y datos/politicas.md (datos FICTICIOS).

Cada herramienta es una función común de Python. El modelo nunca la ejecuta: pide usarla
y el agente (asistente/agente.py) la corre con ejecutar() y le devuelve el resultado.

Desde L07 los autos y su ocupación viven en la base: una reserva hecha en el chat deja de
aparecer como libre. datos/flota.json queda como semilla y como configuración de precios.
"""

import json
import logging
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from asistente import base as bd
from asistente.aprobaciones import BANDEJA, ErrorDeDecision

log = logging.getLogger(__name__)

RAIZ = Path(__file__).resolve().parent.parent
FLOTA = RAIZ / 'datos' / 'flota.json'
POLITICAS = RAIZ / 'datos' / 'politicas.md'
CATEGORIAS = ('economico', 'suv', 'camioneta', 'familiar')
MAX_DIAS = 30


class ErrorHerramienta(ValueError):
    """Error esperable (un dato inválido): se le devuelve al modelo para que corrija o pregunte."""


@lru_cache
def cargar_flota() -> dict:
    """Precios, cargos y temporadas de datos/flota.json. Los autos y su ocupación están en la base."""
    return json.loads(FLOTA.read_text(encoding='utf-8'))


@lru_cache
def cargar_politicas() -> dict[str, str]:
    """Lee las líneas 'P6. texto' de politicas.md y devuelve {'P6': 'texto'}."""
    politicas = {}
    for linea in POLITICAS.read_text(encoding='utf-8').splitlines():
        id_, _, texto = linea.strip().partition('. ')
        if id_.startswith('P') and id_[1:].isdigit() and texto:
            politicas[id_] = texto
    return politicas


def _fecha(texto, campo: str) -> date:
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        raise ErrorHerramienta(f'{campo} tiene que ser una fecha AAAA-MM-DD y llegó {texto!r}') from None


def _rango(desde, hasta) -> tuple[date, date]:
    inicio, fin = _fecha(desde, 'desde'), _fecha(hasta, 'hasta')
    if fin <= inicio:
        raise ErrorHerramienta('hasta (devolución) tiene que ser posterior a desde (retiro)')
    if (fin - inicio).days > MAX_DIAS:
        raise ErrorHerramienta(f'más de {MAX_DIAS} días: lo cotiza una persona del equipo')
    return inicio, fin


def _si_o_no(valor, campo: str) -> bool:
    if not isinstance(valor, bool):
        raise ErrorHerramienta(f'{campo} tiene que ser true o false y llegó {valor!r}')
    return valor


def _es_temporada_alta(dia: date, temporadas: list[dict]) -> bool:
    return any(date.fromisoformat(t['desde']) <= dia <= date.fromisoformat(t['hasta']) for t in temporadas)


def _ficha(auto: dict) -> dict:
    campos = ('id', 'modelo', 'categoria', 'plazas', 'transmision', 'tarifa_diaria', 'cruce_chile')
    return {c: auto[c] for c in campos}


def buscar_disponibilidad(
    desde: str,
    hasta: str,
    categoria: str | None = None,
    cruce_chile: bool = False,
) -> dict:
    """Autos libres entre desde (retiro) y hasta (devolución), con filtros opcionales."""
    inicio, fin = _rango(desde, hasta)
    cruce_chile = _si_o_no(cruce_chile, 'cruce_chile')
    categoria = categoria or None
    if categoria is not None and categoria not in CATEGORIAS:
        raise ErrorHerramienta(f'categoría desconocida {categoria!r}; opciones: {list(CATEGORIAS)}')
    with bd.obtener().conexion() as con:
        libres = [
            _ficha(a)
            for a in bd.listar_autos(con)
            if (categoria is None or a['categoria'] == categoria)
            and (a['cruce_chile'] or not cruce_chile)
            and bd.auto_libre(con, a['id'], inicio.isoformat(), fin.isoformat())
        ]
    return {
        'desde': desde,
        'hasta': hasta,
        'dias': (fin - inicio).days,
        'cantidad': len(libres),
        'autos_libres': libres,
    }


def cotizar(
    auto_id: str,
    desde: str,
    hasta: str,
    retiro_aeropuerto: bool = False,
    mascota: bool = False,
    cruce_chile: bool = False,
) -> dict:
    """Precio total de un auto entre dos fechas, con temporada alta y cargos extra."""
    inicio, fin = _rango(desde, hasta)
    flota = cargar_flota()
    with bd.obtener().conexion() as con:
        auto = bd.buscar_auto(con, auto_id)
        disponible = auto is not None and bd.auto_libre(con, auto_id, inicio.isoformat(), fin.isoformat())
    if auto is None:
        raise ErrorHerramienta(f'no existe el auto {auto_id!r}; usá buscar_disponibilidad para ver los ids')
    pedidos = {
        'retiro_aeropuerto': (_si_o_no(retiro_aeropuerto, 'retiro_aeropuerto'), 'P4'),
        'mascota': (_si_o_no(mascota, 'mascota'), 'P5'),
        'cruce_chile': (_si_o_no(cruce_chile, 'cruce_chile'), 'P6'),
    }
    if cruce_chile and not auto['cruce_chile']:
        raise ErrorHerramienta(f'el auto {auto_id} no tiene permiso para cruzar a Chile')
    cargos = flota['cargos']
    extras = {nombre: cargos[nombre] for nombre, (pedido, _) in pedidos.items() if pedido}
    politicas = ['P2', 'P3'] + [pid for pedido, pid in pedidos.values() if pedido]
    dias = (fin - inicio).days
    tarifa = auto['tarifa_diaria']
    temporadas = flota['temporada_alta']
    dias_alta = sum(_es_temporada_alta(inicio + timedelta(days=i), temporadas) for i in range(dias))
    alquiler = tarifa * dias + tarifa * flota['recargo_temporada_alta_pct'] * dias_alta // 100
    return {
        'auto_id': auto_id,
        'modelo': auto['modelo'],
        'desde': desde,
        'hasta': hasta,
        'dias': dias,
        'disponible': disponible,
        'dias_temporada_alta': dias_alta,
        'alquiler': alquiler,
        'extras': extras,
        'total': alquiler + sum(extras.values()),
        'km_incluidos': flota['km_por_dia'] * dias,
        'garantia_bloqueada': cargos['garantia'],
        'moneda': flota['moneda'],
        'politicas': politicas,
    }


def consultar_politica(politica_id: str) -> dict:
    """Texto completo de una política por su ID (P1 a P10)."""
    politicas = cargar_politicas()
    if politica_id not in politicas:
        raise ErrorHerramienta(f'no existe la política {politica_id!r}; opciones: {sorted(politicas)}')
    return {'id': politica_id, 'texto': politicas[politica_id]}


def buscar_manual(consulta: str) -> dict:
    """RAG como herramienta: el modelo decide cuándo buscar; devuelve evidencia citable con [pág. N]."""
    from rag import citas, recuperar

    if not isinstance(consulta, str) or not consulta.strip():
        raise ErrorHerramienta('consulta tiene que ser un texto con lo que querés buscar')
    return citas.evidencia(recuperar.recuperar(consulta))


def preparar_reserva(
    auto_id: str,
    desde: str,
    hasta: str,
    nombre: str,
    retiro_aeropuerto: bool = False,
    mascota: bool = False,
    cruce_chile: bool = False,
) -> dict:
    """Paso 1 de una reserva: valida, re-verifica que el auto esté libre y deja un borrador."""
    from asistente.reservas import REGISTRO  # import tardío: reservas.py importa este módulo

    return REGISTRO.preparar(
        {
            'auto_id': auto_id,
            'desde': desde,
            'hasta': hasta,
            'nombre': nombre,
            'retiro_aeropuerto': retiro_aeropuerto,
            'mascota': mascota,
            'cruce_chile': cruce_chile,
        }
    )


def crear_reserva(borrador_id: str) -> dict:
    """Paso 2 (ESCRITURA): convierte un borrador en una reserva pendiente. Idempotente."""
    from asistente.reservas import REGISTRO

    if not isinstance(borrador_id, str) or not borrador_id.startswith('B-'):
        raise ErrorHerramienta(
            f'borrador_id tiene que ser el que devolvió preparar_reserva; llegó {borrador_id!r}'
        )
    return REGISTRO.confirmar(borrador_id)


def consultar_reserva(reserva_id: str) -> dict:
    """Estado de una reserva por su código (pendiente, aprobada o cancelada), para el cliente."""
    try:
        return BANDEJA.estado_para_cliente(reserva_id)
    except ErrorDeDecision as e:
        raise ErrorHerramienta(str(e)) from None


# Las que cambian algo en el mundo: el agente las pasa por una puerta antes de correrlas
HERRAMIENTAS_DE_ESCRITURA = frozenset({'crear_reserva'})


FUNCIONES = {
    'buscar_disponibilidad': buscar_disponibilidad,
    'cotizar': cotizar,
    'consultar_politica': consultar_politica,
    'buscar_manual': buscar_manual,
    'preparar_reserva': preparar_reserva,
    'crear_reserva': crear_reserva,
    'consultar_reserva': consultar_reserva,
}

_FECHA = {'type': 'string', 'description': 'Fecha en formato AAAA-MM-DD, por ejemplo 2026-12-20'}


def _herramienta(nombre: str, descripcion: str, propiedades: dict, obligatorios: list[str]) -> dict:
    parametros = {'type': 'object', 'properties': propiedades, 'required': obligatorios}
    funcion = {'name': nombre, 'description': descripcion, 'parameters': parametros}
    return {'type': 'function', 'function': funcion}


# El menú que ve el modelo (formato compatible con OpenAI: Gemini, Groq y Ollama)
HERRAMIENTAS = [
    _herramienta(
        'buscar_disponibilidad',
        'Lista los autos libres para alquilar entre dos fechas. Usala siempre que el cliente pregunte qué '
        'autos hay o si hay disponibilidad. desde es el día de retiro y hasta el de devolución.',
        {
            'desde': _FECHA,
            'hasta': _FECHA,
            'categoria': {
                'type': 'string',
                'enum': list(CATEGORIAS),
                'description': 'Filtra por categoría. Omitila si el cliente no pidió una.',
            },
            'cruce_chile': {
                'type': 'boolean',
                'description': 'true si el cliente quiere cruzar a Chile: solo trae autos con permiso.',
            },
        },
        ['desde', 'hasta'],
    ),
    _herramienta(
        'cotizar',
        'Calcula el precio total de UN auto entre dos fechas, con temporada alta y cargos extra. Usá el id '
        'que devolvió buscar_disponibilidad. Nunca calcules precios sin esta herramienta.',
        {
            'auto_id': {'type': 'string', 'description': 'Id del auto, por ejemplo A03'},
            'desde': _FECHA,
            'hasta': _FECHA,
            'retiro_aeropuerto': {
                'type': 'boolean',
                'description': 'true si retira o devuelve en el aeropuerto',
            },
            'mascota': {'type': 'boolean', 'description': 'true si viaja con mascota'},
            'cruce_chile': {'type': 'boolean', 'description': 'true si va a cruzar a Chile'},
        },
        ['auto_id', 'desde', 'hasta'],
    ),
    _herramienta(
        'consultar_politica',
        'Devuelve el texto de una política de la rentadora. P1 requisitos, P2 garantía, P3 kilometraje, '
        'P4 horarios y aeropuerto, P5 mascotas, P6 cruce a Chile, P7 pagos, P8 cancelación, '
        'P9 combustible, P10 invierno y caminos.',
        {'politica_id': {'type': 'string', 'enum': [f'P{i}' for i in range(1, 11)]}},
        ['politica_id'],
    ),
    _herramienta(
        'buscar_manual',
        'Busca en el manual del cliente procedimientos y condiciones que no están en P1 a P10: pinchaduras, '
        'accidentes, robo, multas, seguro y franquicia, devolución y tolerancia, entrega en el hotel, '
        'conductores adicionales, sillas para bebé, manejo en ripio. Devuelve fragmentos con su cita '
        '[pág. N] lista para copiar, o encontrado false si el manual no lo cubre. No la uses para '
        'saludos, precios ni disponibilidad: para eso están las otras herramientas.',
        {'consulta': {'type': 'string', 'description': 'Qué buscar, en pocas palabras. Ej: pinchadura rueda de auxilio'}},
        ['consulta'],
    ),
    _herramienta(
        'preparar_reserva',
        'Paso 1 para reservar. Valida los datos, verifica que el auto siga libre y devuelve un '
        'borrador con el total y un borrador_id. NO reserva nada. Usala cuando el cliente quiera '
        'reservar un auto concreto con fechas y ya te haya dicho su nombre. Después mostrale el '
        'resumen con el borrador_id y preguntale si confirma.',
        {
            'auto_id': {'type': 'string', 'description': 'Id del auto, por ejemplo A03'},
            'desde': _FECHA,
            'hasta': _FECHA,
            'nombre': {
                'type': 'string',
                'description': 'Nombre y apellido del cliente. Nunca pidas teléfono, mail ni documento.',
            },
            'retiro_aeropuerto': {
                'type': 'boolean',
                'description': 'true si retira o devuelve en el aeropuerto',
            },
            'mascota': {'type': 'boolean', 'description': 'true si viaja con mascota'},
            'cruce_chile': {'type': 'boolean', 'description': 'true si va a cruzar a Chile'},
        },
        ['auto_id', 'desde', 'hasta', 'nombre'],
    ),
    _herramienta(
        'crear_reserva',
        'Paso 2: crea la reserva PENDIENTE de aprobación a partir del borrador_id de preparar_reserva. '
        'Usala solo si el cliente, en su último mensaje, confirmó ese resumen (por ejemplo: sí, '
        'confirmo). Nunca la pidas junto con otra herramienta. Repetirla con el mismo borrador_id '
        'no duplica la reserva.',
        {
            'borrador_id': {
                'type': 'string',
                'description': 'El borrador_id que devolvió preparar_reserva, por ejemplo B-1A2B3C4D',
            },
        },
        ['borrador_id'],
    ),
    _herramienta(
        'consultar_reserva',
        'Devuelve el estado de una reserva por su código (R-...): pendiente_de_aprobacion, aprobada o '
        'cancelada, con un mensaje listo para el cliente. Usala cuando el cliente pregunte cómo va su '
        'reserva. Solo lee: no aprueba ni cambia nada.',
        {
            'reserva_id': {
                'type': 'string',
                'description': 'Código que devolvió crear_reserva, por ejemplo R-1A2B3C4D',
            },
        },
        ['reserva_id'],
    ),
]


def ejecutar(nombre: str, argumentos: dict) -> str:
    """Corre una herramienta y devuelve JSON. Nunca lanza: los errores vuelven como {'error': ...}."""
    funcion = FUNCIONES.get(nombre)
    if funcion is None:
        resultado = {'error': f'herramienta desconocida: {nombre}'}
    else:
        try:
            resultado = funcion(**argumentos)
        except ErrorHerramienta as e:
            resultado = {'error': str(e)}
        except TypeError as e:
            resultado = {'error': f'argumentos inválidos para {nombre}: {e}'}
    # Sin los argumentos: pueden traer el nombre del cliente (datos personales fuera de los logs)
    log.info('herramienta %s -> %s', nombre, 'error' if 'error' in resultado else 'ok')
    return json.dumps(resultado, ensure_ascii=False)


def a_formato_anthropic(herramientas: list[dict] = HERRAMIENTAS) -> list[dict]:
    """Traduce el menú al formato de la Messages API de Claude (name, description, input_schema)."""
    return [
        {
            'name': h['function']['name'],
            'description': h['function']['description'],
            'input_schema': h['function']['parameters'],
        }
        for h in herramientas
    ]
