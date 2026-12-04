# 0018. Aprobación humana de reservas: bandeja del operador y decisiones seguras de reintentar
Fecha: 2026-12-02 · Estado: aceptada

## Contexto
Desde L06 el asistente deja las reservas en estado pendiente_de_aprobacion, pero nadie podía aprobarlas ni rechazarlas y el cliente no tenía forma de saber cómo seguían. Una reserva es una escritura con costo real (bloquea un auto y compromete a la empresa): no la decide el modelo. La decisión humana llega horas después de la conversación, en otro proceso, y puede repetirse (doble clic, dos personas, un comando que se corre dos veces).

## Decisión
- El flujo queda en pausa en la base: la reserva pendiente es el estado y retiene el auto hasta que alguien decide. Nada queda esperando en memoria.
- Máquina de estados: pendiente_de_aprobacion pasa a aprobada o a cancelada (rechazo). No hay otra transición desde la bandeja.
- decidir() es segura de reintentar: la misma decisión otra vez devuelve el mismo resultado sin escribir; una decisión contraria es un conflicto y no cambia nada. Corre en una transacción BEGIN IMMEDIATE con un UPDATE condicional (compare-and-set), y la tabla decisiones tiene una fila por reserva (PRIMARY KEY): la base tampoco acepta dos decisiones.
- Rechazar exige un motivo (lo lee el cliente). Aprobar re-verifica que la fecha de retiro no haya pasado.
- Auditoría: cada decisión guarda qué, quién (usuario del operador), cuándo y por qué. La tabla solo se agrega.
- Bandeja por línea de comandos (python -m scripts.bandeja), la más vieja primero. El cliente ve el estado con su código (herramienta de lectura consultar_reserva y GET /reservas/{codigo}), sin su nombre ni quién decidió. El prompt prohíbe decir aprobada si la base no lo dice.

## Alternativas consideradas
- Aprobar y rechazar por la API pública: cómodo, pero la demo no tiene login y cualquiera podría aprobar. Se suma cuando haya autenticación.
- Esperar la decisión dentro del proceso (input() o un bucle que consulta la base): se pierde con un reinicio, en serverless la instancia se apaga y ocupa un hilo del servidor.
- LangGraph interrupt con checkpointer, OpenAI Agents SDK (needs_approval) o Temporal (signals): resuelven pausar y reanudar, pero atan a un framework que todavía no usamos (L19 y L20). La lógica de negocio (estados, conflicto, auditoría, re-verificación) queda igual con cualquiera.
- Que gane la última decisión: más simple, pero una persona con datos viejos podría deshacer una decisión ya comunicada sin enterarse.
- Editar la reserva desde la bandeja: el cliente tendría que volver a aceptar el resumen (puerta de L06). Se rechaza con motivo y el cliente pide de nuevo.
- Avisar al cliente por mail o WhatsApp (push): necesita datos de contacto que la demo no guarda. Hoy el cliente consulta (pull).

## Consecuencias
- Una reserva pendiente retiene el auto: si nadie decide, el auto queda trabado. Falta un vencimiento automático.
- En Vercel la base vive en /tmp: la bandeja se usa en la Mac, contra datos/rentadora.db.
- Quien conoce un código ve el estado, el auto, las fechas y el total, pero no datos personales.
- Hay que medir la tasa de aprobación: si es casi 100 %, la aprobación se vuelve un sello y conviene automatizar con límites.
