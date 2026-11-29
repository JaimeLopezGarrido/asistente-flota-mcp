# 0014. Citas verificables, negativa sin evidencia y RAG como herramienta del agente
Fecha: 2026-11-27 · Estado: aceptada

## Contexto
buscar_manual (sprints E2 a E4) usaba la búsqueda híbrida del JSON y la base vectorial de L10 había quedado sin conectar. Las citas [pág. N] dependían solo del prompt: con el fallback de proveedores, un modelo chico podía citar una página que nunca se recuperó, y una cita falsa sobre franquicias o multas parece más confiable que una respuesta sin cita.

## Decisión
- RAG agéntico: en el camino del agente, buscar en el manual es una herramienta y el modelo decide cuándo usarla. El camino de políticas sigue siendo un pipeline fijo (siempre busca).
- Recuperación con respaldo (rag/recuperar.py): Qdrant local con umbral 0,62 si está disponible; si no (Vercel, CI, carpeta tomada o índice de otro modelo), la búsqueda híbrida. Si Qdrant devuelve vacío no se usa el respaldo: vacío significa sin evidencia.
- Evidencia citable (rag/citas.py): cada fragmento llega con su cita lista para copiar; sin fragmentos, encontrado false y un aviso de no responder de memoria.
- Verificación de citas en código, en los dos caminos: si la respuesta cita una página que no se recuperó en ese turno, se reemplaza por una negativa honesta y se deriva a una persona.

## Alternativas consideradas
- Solo el prompt: falla con algunos modelos del fallback y no se puede garantizar.
- Quitar la cita inválida y mostrar el resto: deja afirmaciones sin respaldo con apariencia de respaldadas.
- Reintentar con el modelo: suma latencia y costo; queda como mejora posible.
- Citas nativas (search_result de Claude, File Search de Gemini): atan a un proveedor; el proyecto usa varios gratuitos.
- Verificar el respaldo con NLI o un LLM juez: se mide en L13 (evals); hoy solo existencia de la página.

## Consecuencias
- Nunca se muestra una cita a una página que no se recuperó.
- Falso positivo conocido: citar una página recuperada en un turno anterior se bloquea; el prompt pide volver a buscar.
- La búsqueda vectorial pura pierde algunas coincidencias de palabras exactas que la híbrida encontraba; la búsqueda híbrida dentro de Qdrant llega en L12.
- La demo pública no cambia de motor (sigue con la híbrida) pero sí gana la verificación de citas.
