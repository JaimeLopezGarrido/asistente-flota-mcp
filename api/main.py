"""API web del asistente: POST /chat, preferencias (memoria), estado de reservas y GET /salud.

Para correrla en tu Mac:
    python -m uvicorn api.main:app --reload
y abrir http://127.0.0.1:8000/docs
"""

import logging
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.config import Ajustes
from api.esquemas import (
    ErrorApi,
    EstadoReserva,
    IdCliente,
    IdReserva,
    Olvido,
    PedidoChat,
    PedidoPreferencia,
    Preferencias,
    RespuestaChat,
    Salud,
)
from api.sesiones import AlmacenDeSesiones, LimitadorPorMinuto, LimiteAlcanzadoError
from asistente import aprobaciones, atencion, memoria
from asistente.llm import SinProveedorError
from asistente.prompt import envolver_mensaje

VERSION = '0.19.0'
WEB = Path(__file__).resolve().parent.parent / 'web' / 'index.html'
AVISO_SIN_PROVEEDOR = 'El asistente no está disponible en este momento. Probá de nuevo en unos minutos.'

log = logging.getLogger(__name__)


def crear_app(ajustes: Ajustes | None = None) -> FastAPI:
    """Arma la app con sus límites y su CORS. Los tests la crean con ajustes propios."""
    ajustes = ajustes or Ajustes.desde_entorno()
    sesiones = AlmacenDeSesiones(
        max_sesiones=ajustes.max_sesiones,
        max_mensajes=ajustes.max_mensajes_por_sesion,
        max_historial=ajustes.max_historial,
    )
    limitador = LimitadorPorMinuto(ajustes.max_pedidos_por_minuto)

    app = FastAPI(
        title='Asistente de la rentadora (demo)',
        version=VERSION,
        description='Chatbot de atención de una rentadora de autos, con datos ficticios.',
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ajustes.origenes_cors,
        allow_methods=['GET', 'POST', 'PUT', 'DELETE'],
        allow_headers=['Content-Type'],
    )

    @app.get('/salud', response_model=Salud, tags=['estado'])
    def salud() -> Salud:
        """Dice si el servidor está vivo. La usan los monitores y el hosting (E4)."""
        return Salud(estado='ok', version=VERSION, sesiones_activas=sesiones.cantidad())

    @app.post(
        '/chat',
        response_model=RespuestaChat,
        tags=['chat'],
        responses={429: {'model': ErrorApi}, 503: {'model': ErrorApi}},
    )
    def chat(pedido: PedidoChat, request: Request) -> RespuestaChat:
        """Manda un mensaje al asistente. Es def (no async def) porque atender() espera a la red."""
        # Detrás del proxy del hosting, la IP real del visitante viene en X-Forwarded-For
        reenviada = request.headers.get('x-forwarded-for', '').split(',')[0].strip()
        visitante = reenviada or (request.client.host if request.client else 'desconocido')
        sesion_id = pedido.sesion_id or uuid.uuid4().hex
        try:
            limitador.registrar(visitante)
            previos = sesiones.historial(sesion_id)
            if not previos and pedido.historial:
                # Instancia nueva (serverless): usamos lo que guarda el navegador, con los mensajes del
                # usuario envueltos como datos para que no puedan hacerse pasar por instrucciones
                previos = [
                    {
                        'role': m.role,
                        'content': envolver_mensaje(m.content) if m.role == 'user' else m.content,
                    }
                    for m in pedido.historial[-ajustes.max_historial:]
                ]
        except LimiteAlcanzadoError as e:
            cabeceras = {'Retry-After': str(e.reintentar_en)} if e.reintentar_en else None
            log.info('sesión %s: límite alcanzado (%s)', sesion_id[:8], e.motivo)
            raise HTTPException(status_code=429, detail=e.motivo, headers=cabeceras) from e
        # L14: lo que se recuerda de antes: el resumen de esta sesión y las preferencias aceptadas
        resumen = memoria.leer_resumen(sesion_id)
        gustos = memoria.preferencias(pedido.cliente_id) if pedido.cliente_id else {}
        nota = memoria.nota_de_memoria(resumen, gustos)
        try:
            res = atencion.atender(pedido.mensaje, historial=previos, memoria=nota)
        except SinProveedorError as e:
            log.error('sesión %s: ningún proveedor respondió: %s', sesion_id[:8], e)
            raise HTTPException(status_code=503, detail=AVISO_SIN_PROVEEDOR) from e
        # Si el historial creció de más, lo viejo se resume y quedan los últimos mensajes tal cual
        historial, resumen_nuevo = memoria.compactar(
            res.historial, resumen, limite=ajustes.max_historial, presupuesto=ajustes.presupuesto_historial
        )
        restantes = sesiones.guardar(sesion_id, historial)
        if resumen_nuevo != resumen:
            memoria.guardar_resumen(sesion_id, resumen_nuevo)
        usada = [nombre for nombre, hay in (('preferencias', gustos), ('resumen', resumen)) if hay]
        log.info(
            'sesión %s: ruta=%s proveedor=%s herramientas=%s llamadas=%d memoria=%s',
            sesion_id[:8],
            res.ruta,
            res.proveedor,
            res.herramientas,
            res.llamadas_llm,
            usada,
        )
        return RespuestaChat(
            sesion_id=sesion_id,
            respuesta=res.texto,
            ruta=res.ruta,
            motivo=res.motivo,
            herramientas=res.herramientas,
            fuentes=res.fuentes,
            proveedor=res.proveedor,
            llamadas_llm=res.llamadas_llm,
            derivar_a_humano=res.derivar_a_humano,
            mensajes_restantes=restantes,
            memoria=usada,
        )

    @app.get('/clientes/{cliente_id}/preferencias', response_model=Preferencias, tags=['memoria'])
    def ver_preferencias(cliente_id: IdCliente) -> Preferencias:
        """Lo que el asistente recuerda de este cliente (derecho de acceso)."""
        return Preferencias(cliente_id=cliente_id, preferencias=memoria.preferencias(cliente_id))

    @app.put('/clientes/{cliente_id}/preferencias', response_model=Preferencias, tags=['memoria'])
    def guardar_preferencia(cliente_id: IdCliente, pedido: PedidoPreferencia) -> Preferencias:
        """Guarda una preferencia de la lista. Sin consentimiento explícito, la API responde 422."""
        try:
            memoria.guardar_preferencia(cliente_id, pedido.clave, pedido.valor, pedido.consentimiento)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        log.info('cliente %s: preferencia %s guardada con consentimiento', cliente_id[:8], pedido.clave)
        return ver_preferencias(cliente_id)

    @app.delete('/clientes/{cliente_id}/preferencias', response_model=Olvido, tags=['memoria'])
    def olvidar(cliente_id: IdCliente) -> Olvido:
        """Borra todo lo que se recuerda de este cliente (derecho al olvido)."""
        borradas = memoria.olvidar_cliente(cliente_id)
        log.info('cliente %s: %d preferencias borradas a pedido', cliente_id[:8], borradas)
        return Olvido(cliente_id=cliente_id, borradas=borradas)

    @app.get(
        '/reservas/{reserva_id}',
        response_model=EstadoReserva,
        tags=['reservas'],
        responses={404: {'model': ErrorApi}},
    )
    def estado_de_reserva(reserva_id: IdReserva) -> EstadoReserva:
        """Lo que el cliente ve de su reserva con el código: estado y mensaje, sin datos personales."""
        try:
            return EstadoReserva(**aprobaciones.BANDEJA.estado_para_cliente(reserva_id))
        except aprobaciones.ErrorDeDecision as e:
            raise HTTPException(status_code=404, detail=str(e)) from e

    @app.get('/', include_in_schema=False)
    def pagina_del_chat() -> FileResponse:
        """La interfaz web del chat (web/index.html), servida por la misma API: sin problemas de CORS."""
        return FileResponse(WEB, media_type='text/html')

    return app


load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s: %(message)s')
app = crear_app()
