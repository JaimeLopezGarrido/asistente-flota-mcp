# 0016. Evaluación del RAG con un set propio y reglas en código
Fecha: 2026-11-30 · Estado: aceptada

## Contexto
En L12 comparamos modos de recuperación con 18 preguntas y todos sacaron 15/15: el set estaba saturado y no servía para elegir. Además solo medía la recuperación, no lo que ve el cliente, y la fila del modo rerank en realidad midió la híbrida porque el reranker falló las 18 veces sin que la tabla lo distinguiera.

## Decisión
- Set reservado de 20 preguntas nuevas en evals/rag/preguntas.json: 8 directas, 4 multi-sección, 4 parafraseadas y 4 sin respuesta. Cada una con páginas esperadas, respuesta de referencia y datos clave. Las 18 de L12 quedan como set de desarrollo.
- Rúbrica de 0 a 2 calificada en código: correctitud (datos clave presentes, con texto normalizado) y soporte de la cita (cita todas las páginas esperadas y ninguna no recuperada). En las sin respuesta, correcto es abstenerse y no citar.
- Cada pregunta se clasifica como ok, recuperacion (no llegaron todas las páginas esperadas), generacion (llegaron y la respuesta igual falla) o proveedor.
- El runner responde como el camino de políticas de producción: cita agregada si faltaba y citas inventadas bloqueadas.
- Cada corrida guarda un CSV y un reporte de una página en evals/rag/resultados/, con una nota del cambio, el modo y el proveedor que respondieron de verdad, y la comparación pregunta por pregunta (arregladas y rotas) con otra corrida.
- Regla de trabajo: un cambio por corrida.

## Alternativas consideradas
- Ragas, DeepEval o TruLens: métricas estándar con juez LLM. Suman dependencias, llamadas y variabilidad, y miden cosas genéricas; nuestro caso necesita páginas exactas y abstención. Quedan para cuando el set crezca.
- Juez LLM propio: entiende paráfrasis, pero hay que calibrarlo contra una persona. Lo sumamos en L22.
- Solo métricas de recuperación (scripts/comparar_busquedas.py): no ven la mitad de generación.
- Solo revisión manual: no es repetible ni comparable.

## Consecuencias
- Las reglas tienen falsos negativos (otra forma de escribir un dato) y falsos positivos (una clave dentro de otro número): siempre se leen las filas que fallan.
- Con 20 preguntas cada una vale 5 puntos: una diferencia de una pregunta no alcanza para decidir; se mira cuáles cambiaron y se conoce el piso de ruido.
- No evalúa el router ni el agente con herramientas (L22).
- Si el manual cambia, el set se actualiza en el mismo PR.
- Línea base: docs/evidencia/l13-reporte-rag.md.
