# 0017. Memoria: resumen por conversación y preferencias con consentimiento
Fecha: 2026-12-01 · Estado: aceptada

## Contexto
Hasta L13 el asistente recordaba solo los últimos MAX_HISTORIAL mensajes de cada sesión: al pasar el tope, lo más viejo se borraba sin aviso (ventana deslizante) y el cliente tenía que repetir fechas o cuántos viajaban. No había forma de recordar preferencias entre conversaciones, ni de verlas o borrarlas.

## Decisión
- Corto plazo: cuando el historial pasa de MAX_HISTORIAL, los mensajes viejos se resumen con un LLM (con el mismo fallback de proveedores) y quedan los últimos 6 tal cual. El resumen es incremental (resumen anterior + mensajes que salen de la ventana), tiene un tope de 1200 caracteres, pasa por una redacción de mails y números largos y se guarda en la tabla resumenes, que se borra en cascada con su conversación.
- Largo plazo: preferencias de una lista cerrada (categoría, transmisión, silla de bebé, idioma) por cliente_id. Solo se guardan con consentimiento explícito, la última gana, vencen a los 180 días, y se ven y se borran con GET y DELETE /clientes/{id}/preferencias.
- La memoria llega al agente como una nota <memoria> al final del único system prompt, marcada como datos y no como instrucciones. La respuesta de /chat dice qué memoria se usó.
- El estado del flujo (borradores, reservas, confirmación) no es memoria: sigue en sus tablas y en la puerta de escritura, y nunca se deduce de un resumen.
- Migración 3 con CREATE TABLE IF NOT EXISTS: idempotente.

## Alternativas consideradas
- Solo ventana deslizante: gratis y predecible, pero olvida los datos del principio.
- Mandar todo el historial: simple, pero el costo y la latencia crecen en cada turno y la calidad cae con contextos largos.
- Compactación del proveedor (Anthropic) o checkpointer de LangGraph: muy buenos, pero atan a un proveedor o a un framework que todavía no usamos (L19 y L20); el asistente responde con Gemini, Groq u Ollama.
- Que el modelo decida qué recordar con una herramienta: más flexible, pero puede guardar datos sensibles o instrucciones inyectadas. Se revisa con aprobación humana (L15) y evals (L22).
- Recuerdos en una base vectorial, buscados bajo demanda: sobra para cuatro preferencias.
- La nota como un segundo mensaje system: el modo compatible con OpenAI de Gemini puede quedarse solo con el último.
- Columna resumen en conversaciones (ALTER TABLE): en SQLite no es idempotente; una tabla aparte con CASCADE sí.

## Consecuencias
- Una llamada extra al modelo cada vez que se compacta, no en cada turno. Si falla, queda la ventana de siempre.
- El resumen pierde detalle y puede equivocarse: por eso los últimos mensajes quedan textuales y ninguna acción depende de él.
- En la demo no hay login: cliente_id lo manda el propio cliente y quien lo conozca puede leer esas preferencias. Por eso la lista es cerrada y sin datos personales. Con clientes reales, el id sale de la autenticación.
- En Vercel la base vive en /tmp: resúmenes y preferencias se pierden cuando la instancia se apaga (ADR 0010).
- La redacción con expresiones regulares es una red, no una garantía (un DNI con puntos se escapa).
- El camino de políticas sigue sin historial ni memoria: una sola llamada por pregunta.
