# asistente-flota-mcp

![CI](https://github.com/JaimeLopezGarrido/asistente-flota-mcp/actions/workflows/ci.yml/badge.svg)

Asistente que responde disponibilidad, tarifas y políticas de una flota de alquiler, expuesto como servidor MCP, como agente con tool use y como flujo de n8n.

> **Caso:** Rentadora de autos de Bariloche (basado en Proper Rent a Car, datos ficticios). Todos los datos de este repo son ficticios.
> Proyecto 1 del programa *30 días de IA aplicada* (Fundamentos y Claude como herramienta de trabajo).

## Demo

Preguntarle al asistente (desde Claude o desde un chat web/n8n) qué autos hay libres para ciertas fechas, cuánto sale y si se puede cruzar a Chile.

_(GIF o video de la demo: se agrega al cerrar el proyecto)_

## Qué sabe hacer el asistente

- ✓ Responder políticas de la rentadora (requisitos, garantía, Chile, mascotas, pagos) citando la política
- ✓ Buscar autos libres por fechas y categoría con datos del sistema (ficticios)
- ✓ Cotizar con temporada alta y cargos extra, sin inventar precios
- ✓ Elegir el camino según la intención: políticas, cotización, reclamo o fuera de alcance
- ✓ Derivar reclamos a una persona sin gastar llamadas de más
- ✓ Seguir funcionando si un proveedor falla (Gemini, Groq, Ollama)
- ✓ Atender por una API web (FastAPI): sesiones, límites de uso, errores claros y CORS configurable
- ✓ Responder con el manual del cliente (RAG): búsqueda híbrida y citas de página [pág. N]
- ✓ Demo pública con interfaz web: https://asistente-rentadora-demo.vercel.app
- ✓ Dejar una reserva pendiente de aprobación en dos pasos (borrador y sí explícito del cliente), sin duplicados
- ✓ Consultar varias herramientas de lectura a la vez, con timeout, sin cortarse si una falla
- ✓ Guardar reservas y conversaciones en una base SQLite: sobreviven a un reinicio y un auto reservado deja de ofrecerse
- ✓ Explicar con números por qué encuentra cada parte del manual: embeddings y similitud coseno a mano, con un modelo en la nube (Gemini) o local (EmbeddingGemma)
- ✓ Leer PDFs armados como los reales (encabezados, pies de página, secciones que cruzan páginas y tablas) y comparar estrategias de chunking con metadatos de página y sección
- ✓ Guardar el manual en una base vectorial local (Qdrant) y mostrar los fragmentos más parecidos con página, sección y puntaje, con filtros por metadatos
- ✓ Buscar en el manual solo cuando hace falta (el agente decide), citar cada dato con [pág. N], verificar en código que la página citada se haya recuperado y decir que no lo encuentra si no hay evidencia
- ✓ Encontrar la parte justa del manual aunque el cliente use otras palabras o escriba un código exacto: búsqueda híbrida (significado y palabras exactas, fusionadas con RRF) y reranking opcional con un LLM, comparados con un set de 18 preguntas
- ✓ Medir su propio RAG con 20 preguntas de respuesta conocida (directas, de varias secciones, con otras palabras y sin respuesta): correctitud, soporte de la cita y si cada falla es de búsqueda o de respuesta, comparando un cambio por vez
- ✓ Recordar conversaciones largas sin perder el hilo (resume lo viejo y deja lo reciente) y las preferencias del cliente solo si las acepta, con vencimiento y opción de verlas y borrarlas
- ✓ Dejar cada reserva en pausa hasta que una persona la apruebe o la rechace desde una bandeja, con decisiones seguras de reintentar y auditadas, y contarle al cliente el estado con su código
- ✓ Medir cuántos tokens usa cada mensaje, cuántos salen del caché del proveedor y cuánto costaría en la API paga, con el prompt ordenado para aprovechar el caché y un presupuesto de tokens para el historial
- ✓ Usar sus herramientas de consulta desde Claude Code, Claude Desktop, Cursor u otro host compatible, como servidor MCP (solo lectura, por stdio)
- ✓ Funcionar como host MCP: usar sus herramientas por MCP y sumar un servidor externo de solo lectura, con espacio de nombres y lista de permitidas (HERRAMIENTAS_VIA=mcp)
- Próximamente: cierre del proyecto con README final, demo y release v1.0.0 (L19)

## Arquitectura

```mermaid
flowchart LR
  W[Navegador, app o n8n] -->|POST /chat| API[API FastAPI: sesiones, límites y CORS]
  API -->|mensaje e historial| R{Router de intención}
  API -->|resumen y preferencias| MEM[(Memoria en SQLite: resumen por sesión y preferencias con consentimiento)]
  MEM -.->|nota de memoria en el system prompt| A
  R -->|politica| P[Una llamada con las políticas]
  R -->|cotizacion| A[Agente con herramientas]
  R -->|reclamo| H[Respuesta fija y derivar a una persona]
  R -->|fuera_de_alcance| F[Respuesta fija]
  P -->|pide fechas o precios| A
  A --> T[buscar_disponibilidad, cotizar, consultar_politica, buscar_manual]
  A --> PR[preparar_reserva: borrador validado]
  A -->|sí explícito del cliente| G{Puerta de escritura}
  G --> CR[crear_reserva: idempotente]
  CR --> RR[(SQLite: reservas pendientes, borradores y conversaciones)]
  OP[Operador: python -m scripts.bandeja] -->|aprobar o rechazar con motivo, auditado| RR
  RR -->|estado y mensaje| CS[consultar_reserva y GET /reservas/codigo]
  CS --> A
  T --> D[(datos/flota.json y datos/politicas.md)]
  I[rag.ingesta: datos/manual/indice.json] --> V[(Qdrant local: base vectorial, L10)]
  V -->|10 candidatos por significado| FU[Fusión RRF y puerta de coseno]
  B25[BM25 sobre indice.json] -->|10 candidatos por palabras| FU
  FU -->|RAG_MODO=rerank| RK[Reranker LLM: nota de 0 a 3]
  FU -->|buscar_manual: top-3, o búsqueda híbrida del JSON si no hay Qdrant| T
  RK --> T
  A -->|respuesta| CV{Verificar citas: cada pág. citada se recuperó}
  CV -->|cita inventada| NO[No lo encuentro y derivar a una persona]
  EV[evals.rag: 20 preguntas con respuesta conocida] -.->|mide cobertura| FU
  EV -.->|mide correctitud y soporte de la cita| CV
  M[Modelos: Gemini, Groq u Ollama con fallback] -.-> R
  M -.-> P
  M -.-> A
  A -.->|usage de cada vuelta| CO[Medidor: tokens, caché y US$ por mensaje]
  HOST[Claude Code u otro host MCP] -->|stdio: tools/list y tools/call| SM[servidor_mcp: 5 herramientas de lectura, 1 resource y 1 prompt]
  SM -->|mismas funciones que el agente| T
  A -.->|HERRAMIENTAS_VIA=mcp| CM[cliente_mcp: un cliente por servidor, prefijo servidor__ y lista de permitidas]
  CM -->|stdio: tools/list y tools/call| SM
  CM -->|stdio, entorno aparte, sin claves| EXT[mcp-server-time: servidor externo de solo lectura]
```

_(Se actualiza a medida que se suman módulos.)_

## Stack

Python 3.12, SQLite, SDK oficial de MCP, API de LLM con fallback gratuito, n8n, Docker, GitHub Actions

## Cómo correrlo

```bash
git clone https://github.com/JaimeLopezGarrido/asistente-flota-mcp.git && cd asistente-flota-mcp
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # completar claves
pytest

# Probar el asistente contra los 10 casos difíciles (usa las claves de .env)
python -m scripts.correr_casos --repeticiones 3
```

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

## Roadmap

Cada ítem es una issue; se cierra con el commit que la resuelve (`Closes #N`).

- [ ] L01 · Cómo funciona un LLM hoy y el mapa de modelos
- [x] L02 · Context engineering y prompting profesional
- [x] L03 · LLMs desde código: API, streaming y tool use
- [x] L04 · Cómo se entrena un LLM y qué es un transformer
- [x] L05 · Workflows vs agentes: los patrones que funcionan
- [x] L06 · Herramientas profesionales: diseño, validación y escritura segura
- [x] L07 · Persistencia: reservas y conversaciones en una base de datos
- [x] L08 · Embeddings y búsqueda semántica desde cero
- [x] L09 · Ingesta de documentos: PDF, chunking y metadatos
- [x] L10 · Base vectorial: indexar y recuperar
- [x] L11 · Respuestas con citas y RAG como herramienta del agente
- [x] L12 · RAG avanzado: híbrido, reranking y reescritura
- [x] L13 · Evaluar el RAG
- [x] L14 · Memoria del agente
- [x] L15 · Humano en el medio: aprobaciones y acciones seguras
- [x] E1 · Sprint: el chatbot como API web con FastAPI
- [x] E2 a E4 · Sprints: RAG simple con citas, interfaz web y demo pública en Vercel
- [x] L16 · Context engineering avanzado y costos por conversación
- [x] L17 · MCP 1: servidor con las herramientas del negocio
- [x] L18 · MCP 2: cliente propio y servidores externos
- [ ] L19 · Cierre: README final, demo y release v1.0.0

## Decisiones

Ver [docs/decisiones/](docs/decisiones/).

## Licencia

MIT

