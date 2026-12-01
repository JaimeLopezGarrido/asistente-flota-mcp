# Borrador de post: cierre de la unidad de RAG (L08 a L13)

Estado: borrador. Completá los números del reporte (docs/evidencia/l13-reporte-rag.md) antes de publicarlo.

---

En las últimas semanas construí, paso a paso, un asistente que responde con el manual de una rentadora de autos (datos ficticios) y cita la página de cada dato.

Lo que aprendí haciéndolo:

1. Buscar por significado no alcanza: combiné búsqueda semántica y por palabras exactas para no perder códigos ni nombres propios.
2. Una cita no se le cree al modelo: el sistema verifica en código que cada página citada se haya buscado de verdad, y si no, responde que no lo sabe.
3. Lo más importante: medirlo. Armé 20 preguntas con respuesta conocida, incluidas preguntas que el manual no responde. Hoy el asistente resuelve (completá: X de 20) bien y con la cita correcta, y en las preguntas sin respuesta dice que no lo sabe en (completá: X de 4).

El hallazgo que más me sirvió: (completá con una falla real de tu reporte, por ejemplo una pregunta que necesitaba dos secciones y solo encontraba una).

Separar si una falla es de búsqueda o de respuesta cambia por completo qué hay que arreglar. Y un cambio por vez, comparando pregunta por pregunta.

El código es público: https://github.com/JaimeLopezGarrido/asistente-flota-mcp

#IA #RAG #Python #LLM
