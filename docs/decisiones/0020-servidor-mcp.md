# 0020. Servidor MCP con las herramientas de lectura, por stdio y con el SDK oficial v2
Fecha: 2026-12-12 · Estado: aceptada

## Contexto
Las herramientas del asistente solo se podían usar desde el agente del chat (function calling
directo). Queremos usarlas desde otros hosts (Claude Code mientras desarrollamos, Claude Desktop
para el equipo de la rentadora, otros agentes) sin reescribir la integración para cada uno.
MCP es el estándar para eso; la especificación vigente es la 2026-07-28 (sin estado).

## Decisión
- Un servidor MCP en servidor_mcp/servidor.py con el SDK oficial de Python v2 (MCPServer).
- Cada herramienta MCP llama a la función que ya existe en asistente/herramientas.py: una sola
  lógica y dos puertas (agente y MCP). Los ErrorHerramienta vuelven como ToolError (isError).
- Solo lectura: buscar_disponibilidad, cotizar, consultar_politica, buscar_manual y
  consultar_reserva, anotadas con readOnlyHint. Un resource (rentadora://politicas) y un prompt
  (cotizar_viaje).
- Transporte stdio: corre en la máquina de quien lo usa, sin red ni puertos, con las claves del .env.
- Tests con el cliente del SDK en memoria (sin procesos ni red) en la CI.

## Alternativas consideradas
- Exponer también preparar_reserva y crear_reserva: descartado por ahora. Fuera del agente no
  tienen la puerta de escritura ni la confirmación del cliente; cualquier host las podría llamar.
- Streamable HTTP público: haría falta autorización OAuth 2.1 y límites de uso; queda para
  cuando haya un consumidor remoto real.
- Que el agente del chat use el servidor MCP en vez de las funciones: un salto más de latencia
  sin beneficio, porque viven en el mismo proceso.
- SDK de terceros (fastmcp 4.x): más funciones, pero el oficial alcanza y sigue la especificación.

## Consecuencias
- Las mismas herramientas en cualquier host MCP; un cambio en herramientas.py llega a ambas puertas.
- mcp va en requirements-dev.txt: la demo de Vercel no lo instala.
- En stdio, stdout es del protocolo: el servidor no puede usar print.
- Para publicar el servidor por HTTP hay que sumar OAuth 2.1, límites y monitoreo.
