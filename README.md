# Asistente de atención para una rentadora de autos

![CI](https://github.com/JaimeLopezGarrido/asistente-flota-mcp/actions/workflows/ci.yml/badge.svg)

Un chatbot que contesta consultas de clientes, cotiza con precios calculados por código y cita la página del manual de donde sale cada respuesta. Si no tiene evidencia, lo dice y deriva a una persona.

**[Probar la demo](https://asistente-rentadora-demo.vercel.app)** · [Decisiones](docs/decisiones/) · [Resultados de la evaluación](docs/evidencia/l13-reporte-rag.md) · [Guía de uso](docs/guia-de-uso.md)

<img src="docs/img/demo.gif" alt="El asistente cotiza una camioneta y responde qué hacer ante una pinchadura" width="360">

_Respuestas reales del modelo. La flota, los precios, las políticas y los clientes son ficticios._

> **In English:** a customer-support agent for a car rental company. It quotes prices computed by code (never by the model), cites the manual page behind each answer, and hands off to a person when it has no evidence. Bookings need human approval. Python, FastAPI, RAG, tool calling, MCP, evals.

## El problema

Una rentadora chica contesta todos los días lo mismo: qué autos hay, cuánto salen, si se puede cruzar a Chile, qué hacer ante una pinchadura. Un chatbot común ahorra tiempo, pero si inventa un precio o una condición, el problema es peor que no contestar.

Por eso el diseño parte de una regla: **el modelo entiende y redacta; los datos salen del sistema o del manual, y las acciones las confirma una persona.**

## Qué sabe hacer

| | Capacidad | Dónde |
|---|---|---|
| ✓ | Buscar autos libres y cotizar, con temporada alta y cargos extra | Demo y local |
| ✓ | Responder con el manual y las políticas, con la página citada; bloquea citas a páginas que no recuperó | Demo y local |
| ✓ | Elegir el camino según el mensaje: política, cotización, reclamo o fuera de tema | Demo y local |
| ✓ | Seguir andando si un proveedor de modelos falla (Gemini, Groq, Ollama) | Demo y local |
| ✓ | Dejar una reserva pendiente en dos pasos, sin duplicados | Local (en la demo no es permanente) |
| ✓ | Aprobar o rechazar reservas desde una bandeja, con registro de quién y por qué | Local |
| ✓ | Resumir conversaciones largas y recordar preferencias con consentimiento | API y local |
| ✓ | Publicar sus herramientas de consulta por MCP y usar las de otro servidor MCP | Local |

## Arquitectura

```mermaid
flowchart LR
  U[Cliente en el chat web] --> API[API FastAPI: sesiones y límites]
  API --> R{Router de intención}
  R -->|política| P[Una llamada con políticas y manual]
  R -->|cotización o reserva| A[Agente con herramientas]
  R -->|reclamo| H[Deriva a una persona]
  R -->|fuera de tema| F[Respuesta fija]
  P --> B[Búsqueda híbrida en el manual]
  A --> T[Herramientas: disponibilidad, cotización, políticas, manual]
  T --> B
  T --> DB[(SQLite)]
  P --> V{Verificar citas}
  A --> V
  V -->|página recuperada| OK[Respuesta con página citada]
  V -->|cita inventada| H
  A -->|sí explícito del cliente| RES[Reserva pendiente]
  RES --> DB
  O[Operador] -->|aprueba o rechaza| DB
  HOST[Claude Code u otro host MCP] -->|MCP| SM[Servidor MCP: solo lectura]
  SM --> T
  A -.->|opcional| CM[Cliente MCP con lista de permitidas]
  CM --> SM
  CM --> EXT[Servidor MCP externo de hora]
```

## Cómo sé que funciona

**Evaluación del RAG:** 20 preguntas con respuesta y páginas conocidas, calificadas por código. Una pregunta pasa solo si el dato es correcto **y** cita todas las páginas que lo respaldan.

| Medida (búsqueda híbrida, 1/12/2026) | Resultado |
|---|---|
| Pasan el criterio estricto | 7 de 20 |
| Dato correcto, entre las que tienen respuesta en el manual | 14 de 16 |
| Dice que no tiene la información cuando el manual no la trae | 4 de 4 (*) |

La falla más común es la cita: en 7 de esas 14 respuestas el dato es correcto, pero la página falta o está incompleta. (*) El evaluador cuenta esas 4 como fallas porque no reconoce la frase «no tenemos esa información»; es un falso negativo conocido, verificado leyendo las respuestas. [Reporte completo](docs/evidencia/l13-reporte-rag.md).

**Tests:** más de 260, sin red y con modelos simulados. Corren en cada push junto con `ruff` y una búsqueda de claves filtradas. Incluyen diez confirmaciones simultáneas de una reserva y una herramienta MCP no permitida.

## Decisiones clave

Hay 21 registros en [docs/decisiones](docs/decisiones/). Los que mejor explican el proyecto:

- [Un router antes del agente](docs/decisiones/0005-router-de-intencion.md): no todo mensaje necesita un agente con herramientas.
- [Reservas en dos pasos](docs/decisiones/0009-reservas-con-confirmacion.md): la confirmación la controla el código, no el prompt.
- [Citas verificables](docs/decisiones/0014-citas-verificables-y-rag-agentico.md): una cita que no se puede comprobar no llega al cliente.
- [Evaluación con reglas en código](docs/decisiones/0016-evaluacion-del-rag.md): gratis y repetible, a cambio de algún falso negativo.
- [Aprobación humana](docs/decisiones/0018-aprobacion-humana.md): la espera vive en la base y sobrevive a un reinicio.
- [Cliente MCP y servidor externo](docs/decisiones/0021-cliente-mcp-y-servidor-externo.md): el agente decide qué herramientas ajenas acepta.

## Límites

- Es una demo con datos ficticios. No está conectada a un sistema de reservas real.
- En la demo pública la base es temporal: una reserva o un resumen pueden perderse. Un cliente real necesita una base permanente.
- La bandeja del operador se usa en la terminal: no hay login.
- Usa planes gratuitos. Si se agota el cupo, la demo responde que no está disponible.
- El reranking está incluido y apagado: en la comparación el proveedor no respondió, así que no hay prueba de que mejore.
- El prompt está ordenado para aprovechar el caché, pero la medición se cortó por límite de uso: el ahorro no está demostrado.

## Cómo correrlo

Hace falta Python 3.11 o superior y una clave gratuita de Gemini o Groq.

```bash
git clone https://github.com/JaimeLopezGarrido/asistente-flota-mcp.git
cd asistente-flota-mcp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
python -m pytest -q
python -m uvicorn api.main:app
```

Antes del último comando, completá las claves en `.env`. Después abrí http://127.0.0.1:8000. El resto de los comandos está en la [guía de uso](docs/guia-de-uso.md).

## Stack

Python, FastAPI, SQLite, Pydantic, Gemini y Groq (Ollama en local), BM25 y embeddings, Qdrant en local, SDK oficial de MCP, pytest, ruff, GitHub Actions y Vercel. El agente está escrito a mano, sin framework, para entender y controlar cada paso.

## Ideas futuras

El proyecto está cerrado en la versión 1.0.0. Si lo retomara, en este orden:

1. Hacer obligatoria la cita en todas las respuestas del manual y volver a medir.
2. Una base permanente (Postgres o Turso) y vencimiento automático de reservas sin decidir.
3. Una bandeja web para el operador, con login.
4. Repetir las mediciones de reranking y de caché sin límite de uso.

## Cómo se hizo

Lo construí con Claude Code como herramienta, en entregas chicas con revisión, tests y CI. El recorrido está en la [bitácora](docs/portfolio.md) y los cambios en el [CHANGELOG](CHANGELOG.md).

## Licencia

MIT
