# Cambios

## 1.0.0 · 2026-12-28

Primera versión estable: cierre del proyecto.

- README final: problema, demo con GIF, capacidades con el lugar donde anda cada una, arquitectura, resultados de la evaluación, decisiones y límites.
- Se quitaron del README el flujo de n8n y Docker, que no forman parte del repo.
- Los comandos por módulo pasaron a docs/guia-de-uso.md.
- Demo: fechas de ejemplo vigentes y carpetas locales fuera del deploy.
- scripts/grabar_demo.py graba el GIF con el chat real.
- Bitácora completa, historia del proyecto, ficha, pitch en español e inglés y guion de demo.

## 0.20.0 · 2026-12-28

- Cliente MCP propio (L18, asistente/cliente_mcp.py): un cliente por servidor con el SDK oficial v2, tools/list paginado con tope, traducción de inputSchema al formato del modelo y ruteo por el prefijo servidor__herramienta. Lista de permitidas en el host.
- Interruptor HERRAMIENTAS_VIA (directo por defecto, o mcp): el agente usa sus herramientas de lectura por MCP; reservar sigue directo detrás de la puerta de escritura.
- Servidor externo oficial de solo lectura (mcp-server-time 2026.12.5) en su propio entorno, con la versión fijada en requirements-externos.txt y sin claves.
- scripts/probar_mcp.py, 9 tests nuevos con servidores en memoria (sin red) y ADR 0021.

## 0.19.0 · 2026-12-12

- Servidor MCP (L17, servidor_mcp/servidor.py) con el SDK oficial de Python v2 (MCPServer): expone por stdio las herramientas de lectura del asistente (buscar_disponibilidad, cotizar, consultar_politica, buscar_manual y consultar_reserva), anotadas como de solo lectura, más el resource rentadora://politicas y el prompt cotizar_viaje.
- Una sola lógica: cada herramienta MCP llama a asistente/herramientas.py y sus errores vuelven como isError. Las de escritura no se exponen.
- Conectado y probado en Claude Code (claude mcp add). 7 tests nuevos con el cliente del SDK en memoria, sin red, y ADR 0020.

## 0.18.0 · 2026-12-04

- Medidor de costos (L16, asistente/costos.py): el agente suma el usage de cada vuelta (entrada, leídos del caché y salida), lo devuelve en ResultadoAgente.uso y deja una línea de log por mensaje con el costo estimado en la API paga, según una tabla de precios fechada.
- Orden del prompt para el caché: la fecha pasó al final de prompts/agente.md (lo estable primero). python -m scripts.medir_costos muestra tokens y caché por turno con el modelo real; --romper-cache reproduce el error de poner algo cambiante al principio.
- Presupuesto de tokens del historial (PRESUPUESTO_HISTORIAL, 2500 por defecto): se compacta con lo que llegue primero, MAX_HISTORIAL mensajes o el presupuesto. 11 tests nuevos sin red y ADR 0019.

## 0.17.0 · 2026-12-02

- Aprobación humana (L15, asistente/aprobaciones.py): las reservas quedan pendientes hasta que un operador las aprueba o las rechaza desde la bandeja (python -m scripts.bandeja), la más vieja primero.
- Decisiones seguras de reintentar: la misma decisión dos veces no cambia nada, una contraria es un conflicto, rechazar exige motivo y aprobar re-verifica la fecha de retiro. Auditoría en la tabla decisiones (migración 4).
- El cliente ve el estado con su código: herramienta consultar_reserva y GET /reservas/{codigo}, sin datos personales. 15 tests nuevos sin red y ADR 0018.

## 0.16.0 · 2026-12-01

- Memoria de corto plazo (L14, asistente/memoria.py): cuando el historial pasa de MAX_HISTORIAL, los mensajes viejos se resumen con el LLM y quedan los últimos 6; el resumen se guarda en la tabla resumenes y llega al agente como nota <memoria> en el system prompt.
- Memoria de largo plazo: preferencias de una lista cerrada con consentimiento explícito, vencimiento a los 180 días y olvido (GET, PUT y DELETE /clientes/{id}/preferencias). POST /chat acepta cliente_id y devuelve qué memoria usó.
- Redacción de mails y números largos en el resumen. Migración 3 idempotente. 17 tests nuevos sin red y ADR 0017.

## 0.15.0 · 2026-11-30

- Evaluación del RAG (L13, evals/rag/): 20 preguntas nuevas (8 directas, 4 multi-sección, 4 parafraseadas y 4 sin respuesta) con páginas esperadas, respuesta de referencia y datos clave.
- Runner (python -m evals.rag.correr): responde como el camino de políticas, califica correctitud y soporte de la cita de 0 a 2 y clasifica cada falla como recuperación o generación.
- Cada corrida guarda un CSV y un reporte de una página con el modo y el proveedor que respondieron; --comparar lista las preguntas arregladas y rotas.
- Línea base en docs/evidencia/l13-reporte-rag.md. 15 tests nuevos sin red y ADR 0016.

## 0.14.0 · 2026-11-28

- Búsqueda híbrida para el agente (L12): Qdrant y BM25 fusionados con RRF (rag/fusion.py); la puerta de evidencia sigue siendo el coseno 0,62.
- Reranking opcional con Gemini Flash-Lite (rag/reranking.py, RAG_MODO=rerank): nota de 0 a 3 por candidato, quedan los de 2 o más; si falla, sigue la híbrida.
- rag/recuperar.py con cuatro modos (denso, bm25, hibrido y rerank); python -m rag.recuperar --modo para probar cada uno.
- scripts/comparar_busquedas.py: 18 preguntas, acierto@3, MRR, negativas correctas y tiempo por modo. Resultado en docs/evidencia/l12-comparacion.txt.
- 17 tests nuevos sin red y ADR 0015.

## 0.13.0 · 2026-11-27

- buscar_manual como herramienta de RAG agéntico (L11): el agente decide cuándo buscar. Usa Qdrant local con umbral si está indexado y la búsqueda híbrida si no (la demo de Vercel sigue con la híbrida).
- Evidencia citable (rag/citas.py): cada fragmento llega con su cita [pág. N]; sin evidencia, encontrado false y pedido explícito de no responder de memoria.
- Verificación de citas en código (asistente/atencion.py), en los caminos de políticas y del agente: una cita a una página que no se recuperó se reemplaza por una negativa honesta y deriva a una persona.
- python -m rag.recuperar muestra lo que recibe el agente; scripts.atender muestra herramientas y fuentes.
- 11 tests nuevos sin red y ADR 0014.

## 0.12.0 · 2026-11-25

- Base vectorial local (L10, rag/vectorial.py): los 21 fragmentos del manual en Qdrant (modo local, sin servidor), con payload de página, sección, texto, fuente y modelo.
- python -m rag.vectorial muestra los top-k con página, sección y puntaje; filtros por sección y página, umbral, vecinos de un fragmento y comparación con la búsqueda exacta a mano.
- Chequeo de modelo: no busca si el índice se hizo con otro modelo de embeddings.
- 11 tests sin red (Qdrant en memoria) y ADR 0013. La demo pública no cambia.

## 0.11.0 · 2026-11-24

- Folleto PDF de práctica (L09, scripts/generar_folleto.py): el manual en A6 con texto corrido, encabezado, pie de página y una tabla de cargos ficticios.
- Laboratorio de chunking (exploracion/chunking.py): extracción con pypdf, limpieza de encabezados y pies, 4 estrategias con metadatos de fuente, página y sección, y control de datos partidos.
- 15 tests y ADR 0012 (chunking y metadatos).

## 0.10.0 · 2026-11-22

- Laboratorio de embeddings (L08, exploracion/embeddings.py): 20 fichas de políticas y manual, similitud coseno a mano con numpy, casos trampa y modelo local opcional (EmbeddingGemma en Ollama).
- 16 tests sin red y ADR 0011 (modelo de embeddings y límites de la similitud).

## 0.9.0 · 2026-11-21

- Persistencia en SQLite (L07, asistente/base.py): autos, clientes, reservas, borradores y conversaciones, con migraciones numeradas (PRAGMA user_version), claves foráneas, CHECK y transacciones BEGIN IMMEDIATE.
- Las herramientas leen la disponibilidad de la base: una reserva hecha en el chat ya no aparece como libre.
- Las conversaciones de la API sobreviven a un reinicio. Ruta configurable con DB_RUTA.
- scripts/ver_base.py, una base temporal por test (tests/conftest.py) y ADR 0009.

## 0.8.0 · 2026-11-20

- Reservas en dos pasos (asistente/reservas.py): preparar_reserva valida con Pydantic estricto, re-verifica disponibilidad y devuelve un borrador con vigencia; crear_reserva lo convierte en reserva pendiente de aprobación de forma idempotente.
- Puerta de escritura en el agente: confirmación explícita del cliente, una escritura por turno y nunca en el mismo pedido del borrador.
- Lecturas de un turno en paralelo con timeout; los bugs de herramientas vuelven como error al modelo.
- Los logs ya no guardan los argumentos de las herramientas.
- 32 tests nuevos y ADR 0009.

## 0.7.0 · 2026-11-15

- RAG sobre un manual del cliente en PDF (ficticio, 11 páginas): ingesta con pypdf, fragmentos por página, embeddings de Gemini y búsqueda híbrida con BM25 (rag/).
- Herramienta buscar_manual para el agente; la ruta de políticas también consulta el manual.
- Citas obligatorias [pág. N] con el campo paginas_manual en la salida estructurada; la API devuelve las fuentes.
- Segundo modelo de Groq como respaldo (otro cupo de tokens por minuto).
- Interfaz web del chat (web/index.html) servida en / por la API, con ruta, herramientas y fuentes de cada respuesta.
- Demo pública en Vercel: https://asistente-rentadora-demo.vercel.app (historial del navegador para serverless, IP real para el límite por minuto).
- ADR 0007 (RAG) y 0008 (demo en Vercel).

## 0.6.0 · 2026-11-14

- API web con FastAPI (api/): POST /chat con historial por sesión, límites por sesión y por minuto, errores 422, 429 y 503 y CORS configurable; GET /salud y documentación en /docs.
- asistente/atencion.py informa el proveedor y las herramientas usadas.
- tests/test_api.py con el TestClient de FastAPI y proveedores falsos.
- ADR 0006 y entrada E1 en docs/portfolio.md.

## 0.5.0 · 2026-11-11

- Router de intención (asistente/router.py): cuatro rutas, temperatura 0, JSON validado, contexto del último mensaje y ruta por defecto.
- Atención por caminos (asistente/atencion.py): políticas en una llamada, agente para cotizar, reclamos y fuera de alcance sin llamadas extra.
- scripts/atender.py y scripts/comparar_costos.py, con tests del router, de los caminos y de la estimación.
- ADR 0005 y docs/portfolio.md con la bitácora de L02 a L05.

## 0.4.0 · 2026-11-10

- exploracion/: tokenización (tiktoken), temperatura, top-p y muestreo (numpy) y logprobs con Ollama, con tests.
- ADR 0004: conocimiento con herramientas y RAG, sin fine-tuning.
- README: sección de exploración y roadmap actualizado.

## 0.3.0 · 2026-11-08

- Flota ficticia en datos/flota.json y herramientas buscar_disponibilidad, cotizar y consultar_politica, con tests.
- Agente con loop de tool use (formato compatible con OpenAI), límite de vueltas y fallback Gemini, Groq y Ollama.
- Chat por terminal (scripts/chat.py) y demo de streaming (scripts/streaming.py).
- ADR 0003 (tool use).

## 0.2.0 · 2026-11-07

- System prompt con etiquetas XML, reglas con el porqué, few-shot y políticas ficticias numeradas.
- Salida estructurada con JSON schema (Pydantic) y fallback Gemini → Groq → Ollama.
- 10 casos difíciles y `scripts/correr_casos.py` para medir calidad y variabilidad.
- ADR 0001 (modelo) y 0002 (prompt).

## 0.1.0 · 2026-11-07

- Esqueleto del proyecto.
