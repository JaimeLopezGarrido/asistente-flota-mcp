# 0019. Medir tokens y costo por mensaje, ordenar el prompt para el caché y presupuesto de tokens
Fecha: 2026-12-04 · Estado: aceptada

## Contexto
En cada vuelta el agente reenvía todo el contexto: instrucciones, siete herramientas, memoria,
historial y resultados del turno. Hasta ahora no sabíamos cuántos tokens usaba cada mensaje ni
cuántos salían del caché del proveedor; la estimación de L05 era a ojo. La fecha estaba al
principio del prompt y la compactación (ADR 0017) solo miraba la cantidad de mensajes.

## Decisión
- Medir con el usage real de cada llamada (entrada, leídos del caché y salida) y sumarlo por mensaje
  en asistente/costos.py. Costo en US$ con una tabla de precios con fecha de verificación.
- Ordenar el prompt de lo estable a lo variable: reglas y herramientas primero, la fecha y la nota
  de memoria al final. Un test verifica que el principio del prompt no cambia entre días.
- Compactar el historial con lo que llegue primero: MAX_HISTORIAL mensajes o PRESUPUESTO_HISTORIAL
  tokens estimados (4 caracteres por token, sin dependencias nuevas).

## Alternativas consideradas
- Contar con tiktoken antes de mandar: exacto solo para modelos de OpenAI y suma una dependencia al
  producto. Queda para explorar.
- Compactación del lado del servidor (Anthropic compact_20260112, OpenAI Responses): muy buena con
  un solo proveedor, pero el asistente cambia de proveedor con el fallback.
- Caché explícito de Claude: conviene cuando Claude sea el proveedor principal; hoy no está en el
  fallback del agente.

## Consecuencias
- Cada mensaje del agente deja en el log tokens, tasa de caché y costo estimado.
- El medidor no cuenta el router, el resumidor, el reranker ni los intentos fallidos de otros
  proveedores: queda para la observabilidad (L23).
- Compactar invalida el caché una vez: por eso se baja de 20 mensajes a 6 y no de a uno.
- Los precios cambian (Gemini 3.8 Flash se duplica el 2027-01-01): hay que revisar la tabla.
