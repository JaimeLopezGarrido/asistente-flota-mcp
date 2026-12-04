"""Modelos de entrada y salida de la API: Pydantic valida lo que llega y documenta lo que sale."""

from typing import Annotated, Literal

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

LARGO_MAXIMO = 1000
PATRON_SESION = r'^[A-Za-z0-9_-]{8,64}$'

# L14: las únicas preferencias que se guardan (las mismas claves que asistente/memoria.py)
ClavePreferencia = Literal['categoria', 'transmision', 'silla_bebe', 'idioma']
IdCliente = Annotated[
    str, Path(pattern=PATRON_SESION, description='Id estable del cliente: 8 a 64 letras, números, - o _')
]


class MensajePrevio(BaseModel):
    model_config = ConfigDict(extra='forbid')

    role: Literal['user', 'assistant']
    content: str = Field(max_length=4000)


class PedidoChat(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        str_strip_whitespace=True,
        json_schema_extra={
            'examples': [
                {'mensaje': '¿Tienen SUV del 10 al 14 de diciembre?', 'sesion_id': 'demo-sesion-0001'}
            ]
        },
    )

    mensaje: str = Field(min_length=1, max_length=LARGO_MAXIMO, description='Lo que escribe el visitante')
    sesion_id: str | None = Field(
        default=None,
        pattern=PATRON_SESION,
        description='Id de la conversación. Si no lo mandás, la API crea uno y te lo devuelve.',
    )
    historial: list[MensajePrevio] | None = Field(
        default=None,
        max_length=40,
        description='Opcional: los mensajes anteriores que guarda el navegador. Se usan solo si el servidor no '
        'recuerda la sesión (en el hosting serverless cada pedido puede caer en una instancia nueva).',
    )
    cliente_id: str | None = Field(
        default=None,
        pattern=PATRON_SESION,
        description='Opcional (L14): id estable del cliente. Si lo mandás, el asistente usa las '
        'preferencias que ese cliente aceptó guardar.',
    )


class Fuente(BaseModel):
    pagina: int
    seccion: str
    extracto: str


class RespuestaChat(BaseModel):
    sesion_id: str = Field(description='Mandalo en el próximo mensaje para seguir la conversación')
    respuesta: str
    ruta: str = Field(description='Camino del router: politica, cotizacion, reclamo o fuera_de_alcance')
    motivo: str
    herramientas: list[str] = Field(description='Herramientas que usó el agente, en orden')
    fuentes: list[Fuente] = Field(default_factory=list, description='Páginas del manual citadas en la respuesta')
    proveedor: str = Field(description='Quién escribió la respuesta (ninguno si fue una respuesta fija)')
    llamadas_llm: int
    derivar_a_humano: bool
    mensajes_restantes: int
    memoria: list[str] = Field(
        default_factory=list, description='Qué memoria se usó en esta respuesta: preferencias, resumen'
    )


class Salud(BaseModel):
    estado: str
    version: str
    sesiones_activas: int


class ErrorApi(BaseModel):
    detail: str


class PedidoPreferencia(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        str_strip_whitespace=True,
        json_schema_extra={
            'examples': [{'clave': 'transmision', 'valor': 'automatica', 'consentimiento': True}]
        },
    )

    clave: ClavePreferencia
    valor: str = Field(min_length=1, max_length=20)
    consentimiento: Literal[True] = Field(
        description='Tiene que ser true: el cliente aceptó, en este momento, que lo recordemos'
    )


class Preferencias(BaseModel):
    cliente_id: str
    preferencias: dict[str, str] = Field(description='Lo que el cliente aceptó que recordemos')


class Olvido(BaseModel):
    cliente_id: str
    borradas: int = Field(description='Cuántas preferencias se borraron')


# L15: lo que ve el cliente de su reserva con el código (sin su nombre ni quién decidió)
PATRON_RESERVA = r'^R-[0-9A-F]{8}$'
IdReserva = Annotated[
    str, Path(pattern=PATRON_RESERVA, description='Código de la reserva, por ejemplo R-1A2B3C4D')
]


class EstadoReserva(BaseModel):
    reserva_id: str
    estado: Literal['pendiente_de_aprobacion', 'aprobada', 'cancelada']
    auto_id: str
    desde: str
    hasta: str
    total: int
    mensaje: str = Field(description='Qué decirle al cliente, en simple')
