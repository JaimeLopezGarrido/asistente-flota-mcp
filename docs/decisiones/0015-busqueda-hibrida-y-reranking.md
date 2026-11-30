# 0015. Búsqueda híbrida con RRF y reranking opcional
Fecha: 2026-11-28 · Estado: aceptada

## Contexto
Desde L11 el agente busca en Qdrant solo por significado (coseno con umbral 0,62). La búsqueda por significado pierde coincidencias exactas (códigos de reserva como PRC-2418, nombres como Cardenal Samoré, montos) que la búsqueda híbrida del JSON sí encontraba, y a veces trae primero un fragmento parecido en general y no el que responde.

## Decisión
- Primer paso amplio: Qdrant (10 candidatos por significado) y BM25 sobre indice.json (10 por palabras exactas).
- Fusión con RRF, k = 60 (rag/fusion.py): combina posiciones, no puntajes, porque coseno y BM25 no están en la misma escala.
- La puerta de evidencia no cambia: en modo hibrido un fragmento cuenta como evidencia solo si su coseno es de al menos 0,62. RRF ordena; no decide si hay respuesta.
- Reranking opcional (RAG_MODO=rerank, rag/reranking.py): Gemini Flash-Lite pone una nota de 0 a 3 a los 8 primeros candidatos y quedan los de nota 2 o más. Si falla, sigue la híbrida.
- Modo por defecto: hibrido. scripts/comparar_busquedas.py compara denso, bm25, hibrido y rerank con 18 preguntas (15 con respuesta y 3 fuera del manual). Resultado: docs/evidencia/l12-comparacion.txt.

## Alternativas consideradas
- Sumar puntajes normalizados (lo que hace rag/buscar.py): depende de la normalización y de un peso que hay que calibrar.
- Híbrida dentro de Qdrant (prefetch con FusionQuery, o el BM25 nativo de Qdrant 1.20): mejor a escala; acá el corpus tiene 21 fragmentos y BM25 ya existía en Python. Queda para cuando haya más documentos o un servidor de Qdrant.
- Cross-encoder local (bge-reranker-v2-m3) o API de reranking (Cohere Rerank 4, Voyage, Jina): más rápidos que un LLM, pero suman una dependencia pesada o una cuenta más. El LLM gratis alcanza para la demo y se cambia en un solo módulo.
- Reescritura de consulta (multi-query, HyDE): el agente ya escribe su propia consulta al llamar a buscar_manual (L11); se mide antes de sumar llamadas.
- Contexto largo (el manual entero en el prompt): viable con 11 páginas, pero no escala a más documentos y cuesta más tokens por mensaje.

## Consecuencias
- Las consultas con códigos o nombres propios suben en el ranking sin perder la negativa honesta.
- Un fragmento que solo encuentra BM25 y tiene coseno bajo no cuenta como evidencia en modo hibrido: solo el reranker lo puede rescatar.
- El modo rerank suma una llamada al modelo por búsqueda (latencia y cuota del plan gratis); queda opcional.
- La demo de Vercel sigue con la búsqueda híbrida del JSON (sin Qdrant).
