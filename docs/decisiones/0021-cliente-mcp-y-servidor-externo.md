# 0021. Cliente MCP propio en el agente y un servidor externo de solo lectura
Fecha: 2026-12-28 · Estado: aceptada

## Contexto
Desde el ADR 0020 las herramientas de lectura se publican como servidor MCP, pero el agente solo
sabía usarlas como funciones directas. Queremos que el agente pueda funcionar como host MCP:
consumir servidores (el propio y de terceros) sin reescribir integraciones, con las barandas de
seguridad del lado del host.

## Decisión
- asistente/cliente_mcp.py: un cliente por servidor (SDK oficial v2, stdio). Descubre con tools/list
  paginado (tope de páginas y de tiempo), traduce inputSchema al formato compatible con OpenAI
  (sin title ni anyOf con null) y rutea por el prefijo servidor__herramienta.
- Lista de permitidas por servidor en el host (PERMITIDAS): no confiamos en las anotaciones de un
  servidor ajeno. Lo no permitido no llega al modelo ni al servidor.
- Resultados: structuredContent si hay, el texto (recortado) si no, isError como {'error': ...}.
  Fallas de protocolo, proceso o timeout vuelven como error genérico reintentable.
- Interruptor HERRAMIENTAS_VIA: directo (por defecto, y en Vercel) o mcp. Import tardío del
  cliente: mcp sigue solo en requirements-dev.txt. Reservar nunca pasa por MCP.
- Servidor externo: mcp-server-time (referencia oficial, solo lectura, sin red), versión fijada en
  requirements-externos.txt, en su propio entorno (.venv-externos) y sin ninguna variable secreta.

## Alternativas consideradas
- Que el agente use siempre MCP: más latencia y modos de falla sin beneficio, porque las
  herramientas viven en el mismo proceso. Queda detrás del interruptor.
- Conexiones persistentes (un cliente abierto por servidor durante toda la vida del proceso): más
  rápido, pero exige manejar un event loop propio junto al pool de hilos del agente. Para la
  demo alcanza con abrir y cerrar por operación; es el próximo paso si se usa en serio.
- Un servidor externo remoto: exige OAuth o claves y le manda datos a un tercero. Para aprender,
  uno local de solo lectura no tiene riesgo.
- El conector MCP de la API del proveedor: solo servidores remotos y sin lugar para nuestros filtros.

## Consecuencias
- El agente es un host MCP real, probado con servidores en memoria (sin red) en la CI.
- Con HERRAMIENTAS_VIA=mcp cada herramienta lanza un proceso: más lento (segundos) que la vía directa.
- Subir la versión de un servidor externo es una decisión explícita (rug pull).
- Falta para producción: huella del catálogo y aprobación de cambios (list_changed), conexiones
  persistentes y métricas por servidor (fuera del alcance de este proyecto).
