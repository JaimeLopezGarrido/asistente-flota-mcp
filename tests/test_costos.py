import os
from datetime import date
from types import SimpleNamespace

import pytest

from api.config import Ajustes
from asistente import agente, memoria
from asistente.costos import PRECIOS, Uso, costo_usd, describir, estimar_tokens, uso_de


def _respuesta(entrada: int, cacheados: int | None, salida: int) -> SimpleNamespace:
    """Imita una respuesta compatible con OpenAI con su usage."""
    detalles = None if cacheados is None else SimpleNamespace(cached_tokens=cacheados)
    usage = SimpleNamespace(prompt_tokens=entrada, completion_tokens=salida, prompt_tokens_details=detalles)
    return SimpleNamespace(usage=usage)


class _Llamada:
    """Imita un tool_call del SDK de OpenAI."""

    def __init__(self):
        self.id = 'call_1'
        self.function = SimpleNamespace(name='consultar_politica', arguments='{"politica_id": "P5"}')

    def model_dump(self, **_opciones) -> dict:
        funcion = {'name': self.function.name, 'arguments': self.function.arguments}
        return {'id': self.id, 'type': 'function', 'function': funcion}


def _charla(cantidad: int, largo: int) -> list[dict]:
    roles = ('user', 'assistant')
    return [{'role': roles[i % 2], 'content': f'mensaje {i} ' + 'x' * largo} for i in range(cantidad)]


def test_uso_lee_entrada_cache_y_salida():
    uso = uso_de(_respuesta(4641, 4608, 120))
    assert (uso.entrada, uso.cacheados, uso.salida, uso.llamadas) == (4641, 4608, 120, 1)
    assert uso.tasa_de_cache == pytest.approx(0.993, abs=0.001)


def test_sin_usage_o_sin_detalle_de_cache_cuenta_cero():
    assert uso_de(SimpleNamespace()).entrada == 0
    assert uso_de(_respuesta(100, None, 10)).cacheados == 0


def test_sumar_acumula_las_vueltas():
    total = Uso()
    total.sumar(uso_de(_respuesta(3000, 0, 50)))
    total.sumar(uso_de(_respuesta(3200, 2900, 80)))
    assert (total.entrada, total.cacheados, total.salida, total.llamadas) == (6200, 2900, 130, 2)


def test_el_cache_abarata_la_entrada():
    sin_cache = costo_usd('openai/gpt-oss-20b', Uso(entrada=1_000_000))
    con_cache = costo_usd('openai/gpt-oss-20b', Uso(entrada=1_000_000, cacheados=1_000_000))
    assert sin_cache == pytest.approx(PRECIOS['openai/gpt-oss-20b'][0])
    assert con_cache < sin_cache


def test_alias_y_modelo_sin_precio():
    assert costo_usd('gemini-flash-latest', Uso(entrada=10)) is not None
    assert costo_usd('modelo-inventado', Uso(entrada=10)) is None
    assert 'sin precio' in describir('modelo-inventado', Uso(entrada=10))


def test_estimar_tokens_crece_con_el_texto():
    corto = [{'role': 'user', 'content': 'hola'}]
    largo = [{'role': 'user', 'content': 'hola ' * 400}]
    assert estimar_tokens(largo) > estimar_tokens(corto) + 400


def test_el_agente_suma_el_uso_de_todas_las_vueltas(monkeypatch):
    guion = [
        (SimpleNamespace(content=None, tool_calls=[_Llamada()]), _respuesta(3000, 0, 40)),
        (SimpleNamespace(content='Sí, con jaula (P5).', tool_calls=None), _respuesta(3150, 2944, 30)),
    ]

    def crear(**_kwargs):
        mensaje, respuesta = guion.pop(0)
        respuesta.choices = [SimpleNamespace(message=mensaje)]
        return respuesta

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=crear)))
    monkeypatch.setattr(agente, 'crear_cliente', lambda nombre: (cliente, 'openai/gpt-oss-20b'))
    res = agente.conversar('¿Puedo llevar a mi perro?', proveedores=['falso'])
    assert (res.uso.llamadas, res.uso.entrada, res.uso.cacheados) == (2, 6150, 2944)


def test_la_fecha_va_al_final_y_el_principio_no_cambia_entre_dias():
    hoy = agente.cargar_instrucciones(date(2026, 12, 4))
    manana = agente.cargar_instrucciones(date(2026, 12, 5))
    comun = len(os.path.commonprefix([hoy, manana]))
    assert comun > 0.9 * len(hoy)


def test_compacta_por_tokens_aunque_haya_pocos_mensajes():
    historial = _charla(4, 2000)  # 4 mensajes de unos 500 tokens cada uno
    nuevo, resumen = memoria.compactar(
        historial, '', limite=20, resumidor=lambda previo, viejos: '- resumen', presupuesto=500
    )
    assert resumen == '- resumen'
    assert len(nuevo) == 2
    assert nuevo[0]['role'] == 'user'


def test_dentro_del_presupuesto_no_compacta():
    historial = _charla(4, 100)
    nuevo, resumen = memoria.compactar(
        historial, '', limite=20, resumidor=lambda previo, viejos: 'no', presupuesto=5000
    )
    assert (nuevo, resumen) == (historial, '')


def test_presupuesto_desde_el_entorno(monkeypatch):
    monkeypatch.setenv('PRESUPUESTO_HISTORIAL', '1200')
    assert Ajustes.desde_entorno().presupuesto_historial == 1200
