# Guía de uso

Todos los comandos, por módulo. Se corren desde la raíz del repo, con el entorno virtual activo.

## Probar el agente

```bash
python -m scripts.chat                       # chat en la terminal (usa las claves de .env)
python -m scripts.chat --proveedores groq    # forzar un proveedor
python -m scripts.streaming                  # demo de streaming
```

## Demo online

https://asistente-rentadora-demo.vercel.app (datos ficticios). Debajo de cada respuesta se ve la ruta del router, las herramientas usadas, el proveedor y las páginas del manual citadas.

## Probar el RAG

~~~bash
python -m scripts.generar_manual    # regenera el PDF desde datos/manual/manual_rentadora.md
python -m rag.ingesta               # PDF -> fragmentos -> embeddings -> datos/manual/indice.json
python -m rag.buscar "¿qué hago si pincho una goma?"   # muestra los fragmentos con su página
python -m rag.recuperar '¿Entregan el auto en el hotel?'  # lo que recibe el agente: Qdrant o híbrida
python -m rag.recuperar --modo rerank 'perdí la llave del auto'  # híbrida y después el reranker
python -m scripts.comparar_busquedas --detalle    # denso vs bm25 vs híbrida vs rerank
python -m evals.rag.correr --nota 'qué cambié'     # evaluación: 20 preguntas, tabla y reporte (L13)
~~~

El agente usa buscar_manual cuando lo necesita y cita [pág. N]. Si una respuesta cita una página que no se recuperó, se reemplaza por una negativa y se deriva a una persona. Decisión: ADR 0014.

## Probar la base vectorial

~~~bash
python -m rag.vectorial --indexar                       # carga indice.json en Qdrant local (datos/vectorial/)
python -m rag.vectorial '¿Puedo cruzar a Chile?'        # top-3 con página, sección y puntaje
python -m rag.vectorial --secciones                     # secciones para filtrar
python -m rag.vectorial 'mascotas' --k 5 --seccion '10. Preguntas frecuentes'
python -m rag.vectorial 'pinché una goma' --comparar    # compara con la búsqueda exacta a mano
~~~

La carpeta datos/vectorial/ no se versiona: se regenera desde indice.json. Decisión: ADR 0013.

## Probar la API web

~~~bash
python -m uvicorn api.main:app --reload   # y abrir http://127.0.0.1:8000/docs
curl -s -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' -d '{"mensaje": "¿Aceptan mascotas?"}'
~~~

`POST /chat` recibe `mensaje` y `sesion_id` (opcional) y devuelve la respuesta con la ruta del router, las herramientas usadas y el proveedor. `GET /salud` dice si el servidor está vivo. Límites y orígenes permitidos: ver `.env.example` y el ADR 0006.

## Probar la memoria

~~~bash
MAX_HISTORIAL=6 python -m uvicorn api.main:app   # resume antes, para verlo en pocos mensajes
curl -s -X PUT http://127.0.0.1:8000/clientes/cliente-demo-0001/preferencias -H 'Content-Type: application/json' -d '{"clave": "transmision", "valor": "automatica", "consentimiento": true}'
curl -s http://127.0.0.1:8000/clientes/cliente-demo-0001/preferencias              # ver lo que se recuerda
curl -s -X DELETE http://127.0.0.1:8000/clientes/cliente-demo-0001/preferencias    # olvidar todo
sqlite3 -header -column datos/rentadora.db 'SELECT sesion_id, texto FROM resumenes;'
~~~

Corto plazo: cuando el historial pasa de MAX_HISTORIAL mensajes, los viejos se resumen y quedan los últimos 6. Largo plazo: preferencias de una lista cerrada, solo con consentimiento, que vencen a los 180 días. POST /chat acepta cliente_id y devuelve en memoria qué se usó. Decisión: ADR 0017.

## Aprobar reservas (bandeja del operador)

~~~bash
python -m scripts.bandeja                                  # pendientes, la más vieja primero
python -m scripts.bandeja aprobar R-1A2B3C4D               # repetirlo es seguro: no cambia nada
python -m scripts.bandeja rechazar R-1A2B3C4D --motivo 'El auto entra a service'
python -m scripts.bandeja estado R-1A2B3C4D                # lo que ve el cliente
curl -s http://127.0.0.1:8000/reservas/R-1A2B3C4D          # lo mismo, por la API
~~~

Las reservas que deja el asistente quedan pendientes hasta que una persona decide; quién decide sale de OPERADOR en .env. Cada decisión queda en la tabla decisiones (qué, quién, cuándo y por qué). Aprobar y rechazar no están en la API pública porque la demo no tiene login. Decisión: ADR 0018.

## Medir tokens y costos

~~~bash
python -m scripts.medir_costos                   # tokens, caché y US$ por turno (Groq)
python -m scripts.medir_costos --romper-cache    # el error clásico, para comparar
~~~

Cada llamada devuelve usage; asistente/costos.py lo suma por mensaje y lo pasa a dólares con la tabla PRECIOS (con fecha de verificación). Lo estable va primero en el prompt y lo que cambia (fecha y memoria) al final, para que el proveedor reutilice el caché. El historial se compacta al pasar de MAX_HISTORIAL mensajes o de PRESUPUESTO_HISTORIAL tokens. Decisión: ADR 0019.

## Usar las herramientas por MCP

~~~bash
claude mcp add --env PYTHONPATH="$PWD" --transport stdio rentadora -- "$PWD/.venv/bin/python" -m servidor_mcp.servidor
claude mcp list                                  # rentadora: ... ✔ Connected
python -m pytest tests/test_servidor_mcp.py -v  # el protocolo con un cliente en memoria
~~~

servidor_mcp/servidor.py expone por MCP (SDK oficial v2, stdio) las herramientas de lectura del asistente, el resource rentadora://politicas y el prompt cotizar_viaje. Cada herramienta llama a la misma función que usa el agente. Las de escritura no se exponen. Decisión: ADR 0020.

## El agente como host MCP

~~~bash
python -m venv .venv-externos && .venv-externos/bin/python -m pip install -r requirements-externos.txt
python -m scripts.probar_mcp      # menú con prefijos, ruteo y lista de permitidas, sin LLM
HERRAMIENTAS_VIA=mcp python -m scripts.chat --una '¿Qué hora es y qué SUV hay del 10 al 14 de enero de 2027?'
python -m pytest tests/test_cliente_mcp.py -v
~~~

asistente/cliente_mcp.py conecta por stdio el servidor propio y mcp-server-time (externo oficial, solo lectura, versión fijada, sin claves), traduce sus herramientas al formato del modelo con el prefijo servidor__ y solo deja pasar las de la lista de permitidas. Por defecto el agente usa las funciones directas (más rápido; la demo de Vercel no instala mcp). Decisión: ADR 0021.

## Ver la base de datos

~~~bash
python -m scripts.ver_base                  # versión del esquema, filas por tabla y reservas de la demo
sqlite3 -header -column datos/rentadora.db 'SELECT * FROM reservas;'
~~~

La base se crea sola desde `datos/flota.json` la primera vez. Para empezar de cero: `rm datos/rentadora.db*`.

## Probar el router

```bash
python -m scripts.atender                 # chat que muestra la ruta elegida
python -m scripts.atender --detalle       # con los logs del router
python -m scripts.comparar_costos         # tokens estimados: todo al agente vs con router
```

## Exploración: cómo funciona un LLM por dentro

```bash
python -m exploracion.tokens                            # cómo se tokenizan frases de la rentadora
python -m exploracion.probabilidades                    # temperatura, top-p y muestreo con numpy
python -m exploracion.logprobs_ollama --temperatura 0   # opcional: logprobs reales con Ollama
python -m exploracion.embeddings                        # embeddings y similitud coseno a mano (L08)
python -m exploracion.embeddings --trampas              # casos donde la similitud engaña
python -m scripts.generar_folleto                       # folleto PDF de práctica (L09)
python -m exploracion.chunking                          # 4 estrategias de chunking y qué se pierde
```
