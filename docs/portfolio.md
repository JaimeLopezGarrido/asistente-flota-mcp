# Bitácora del proyecto

Qué construí en cada sesión, qué decidí y cómo lo explicaría. Todos los datos del proyecto son ficticios.

## L02 · Prompt profesional y salida estructurada

**Qué construí:** el system prompt del asistente con etiquetas XML, reglas que explican el porqué, ejemplos y las políticas numeradas; y una salida JSON validada con Pydantic (intención, respuesta, datos faltantes, derivar a humano y políticas usadas).

**Decisión y trade-off:** elegí salida estructurada con JSON schema en vez de texto libre: el código puede decidir (por ejemplo, derivar a una persona) sin adivinar. A cambio, el prompt es más largo y algunos proveedores no combinan esquema con herramientas.

**Evidencia:** `python -m scripts.correr_casos --repeticiones 3` corre 10 casos difíciles (inyección, reclamos, fechas ambiguas) y muestra cuántos cumplen.

**Cómo lo explicaría:** Antes de escribir código, diseñé las instrucciones del asistente como un documento con secciones y reglas justificadas. Le pedí al modelo que siempre conteste en un formato fijo, así el sistema sabe cuándo derivar a una persona. Armé 10 casos difíciles para medir si cumple, en vez de confiar en que funciona. Eso me permite cambiar el prompt sin miedo a romper algo.

## L03 · Function calling y fallback de proveedores

**Qué construí:** un agente con tool use sobre la flota ficticia: herramientas de disponibilidad, cotización y políticas, con el loop de herramientas, límite de vueltas y fallback entre Gemini, Groq y Ollama.

**Decisión y trade-off:** los precios los calcula siempre el código, nunca el modelo: más llamadas, pero cero montos inventados. Usé el formato compatible con OpenAI para cambiar de proveedor sin reescribir el agente.

**Evidencia:** `python -m pytest tests/test_agente.py tests/test_herramientas.py -q` en verde, y `python -m scripts.chat` respondiendo una cotización con las herramientas usadas.

**Cómo lo explicaría:** El modelo entiende lo que pide el cliente, pero los datos salen del sistema: cuando hace falta un precio, el modelo pide la herramienta y mi código la ejecuta. Así el asistente no inventa disponibilidad ni tarifas. Si un proveedor falla o se queda sin cuota, pasa al siguiente sin que el cliente lo note. Y tiene un límite de vueltas para que nunca quede en un loop.

## L04 · Tokens, temperatura y RAG vs fine-tuning

**Qué construí:** scripts en exploracion/ que muestran cómo se tokeniza un mensaje y cómo la temperatura y top-p cambian las probabilidades del próximo token (numpy y logprobs con Ollama). Y el ADR 0004.

**Decisión y trade-off:** el conocimiento del negocio va por herramientas y RAG, no por fine-tuning: se actualiza editando datos, sin reentrenar, y permite citar la fuente. Fine-tuning queda para cambiar estilo o formato si algún día hace falta.

**Evidencia:** `python -m exploracion.probabilidades` muestra la misma distribución con temperatura 0,2, 1 y 2.

**Cómo lo explicaría:** Quise entender qué pasa adentro del modelo para tomar mejores decisiones técnicas. Por eso uso temperatura baja donde necesito respuestas estables. También documenté por qué no entreno un modelo propio: las políticas y la flota cambian seguido y es más barato y seguro que el modelo las consulte. Cada decisión importante queda escrita en un ADR.

## L05 · Router de intención antes del agente

**Qué construí:** un router que clasifica cada mensaje (política, cotización, reclamo o fuera de alcance) y lo manda al camino más simple que lo resuelve: una llamada para políticas, el agente para cotizar y respuestas fijas para reclamos y consultas ajenas.

**Decisión y trade-off:** elegí workflow por fuera y agente por dentro, en vez de mandar todo al agente. Gano menos tokens en promedio y reclamos que llegan a una persona sin vueltas; a cambio, las cotizaciones suman una llamada. Descarté reglas por palabras clave (fallan con mensajes mezclados) y un framework de agentes (demasiado para cuatro rutas).

**Evidencia:** `python -m scripts.comparar_costos`: 2660 tokens de entrada por mensaje solo con el agente contra 2240 con router (16 % menos), con 2,10 contra 2,45 llamadas por mensaje. 24 tests nuevos en verde.

**Cómo lo explicaría:** No todos los mensajes necesitan un agente con herramientas. Puse un clasificador en la puerta que decide el camino: las preguntas de políticas se responden con una sola llamada y los reclamos van directo a una persona. El agente queda para lo que de verdad es abierto, como cotizar con fechas. Medí el efecto en tokens antes de afirmarlo, y si el clasificador falla, el sistema usa el camino más capaz en lugar de cortarse.

## E1 · El chatbot como API web con FastAPI

**Qué construí:** una API web con FastAPI delante del asistente. `POST /chat` recibe el mensaje y un id de sesión y devuelve la respuesta con la ruta que eligió el router, las herramientas usadas y el proveedor que respondió; `GET /salud` sirve para monitoreo. Guarda el historial por sesión, limita el uso por sesión y por minuto y responde errores claros (422, 429 y 503).

**Decisión y trade-off:** elegí FastAPI con sesiones en memoria y límites propios en vez de una base de datos y una librería de rate limiting: menos piezas para una demo de un solo proceso. A cambio, las conversaciones se pierden al reiniciar y no escala a varios procesos (queda para L07). CORS con la lista exacta de orígenes por variable de entorno, nunca `*`, para que otra web no pueda gastar la cuota de la demo.

**Evidencia:** `python -m pytest -q` en verde, con 16 tests nuevos de la API (TestClient y proveedores falsos, sin internet), y la documentación automática funcionando:

![Documentación automática de la API en /docs](img/e1-docs.png)

**Cómo lo explicaría:** El asistente ya no vive solo en mi terminal: cualquier web, app o flujo de n8n le puede hablar por HTTP con un contrato documentado en /docs. Cada respuesta dice qué camino tomó, qué herramientas usó y qué modelo contestó, así puedo comprobar que no inventa. Antes de abrirlo al público le puse límites de uso, porque una demo sin límites se queda sin cuota en minutos. Y los errores son claros para el usuario sin mostrar detalles internos.

### Cómo lo cuento en la entrevista

**ES:** Convertí un asistente que solo andaba en mi terminal en un servicio web con un contrato claro y documentado automáticamente. Cada respuesta muestra la ruta del router, las herramientas usadas y el proveedor, y eso me permite validar que la IA no inventa datos y depurar rápido. Lo protegí con límites de uso y errores claros antes de publicarlo, con tests que no dependen de ningún proveedor. Lo entregué en un PR chico con CI en verde y dejé anotado lo que sigue (persistencia) para la próxima iteración.

**EN:** I turned an assistant that only ran in my terminal into a web service with a clear, auto-documented contract. Every response shows the router's route, the tools used and the provider that answered, which lets me verify the AI isn't making data up and debug quickly. I added usage limits and clear error handling before making it public, covered by tests that don't depend on any LLM provider. I shipped it as a small PR with green CI and documented the next step (persistence) for the following iteration.


## E2 a E4 · RAG con citas, interfaz web y demo pública

**Qué construí:** el asistente ahora responde con un manual del cliente en PDF: lo corta en fragmentos con su página, los indexa con embeddings y búsqueda por palabras, y cada respuesta cita la página de donde sale. Sumé una interfaz web que muestra la ruta, las herramientas y las fuentes, y lo publiqué en Vercel: https://asistente-rentadora-demo.vercel.app

**Decisión y trade-off:** búsqueda híbrida (embeddings + BM25) en un índice JSON en lugar de una base vectorial: para 21 fragmentos es instantáneo y no suma infraestructura, y si Gemini se cae la búsqueda sigue por palabras. Las citas las exijo en la salida estructurada (campo paginas_manual) porque en la prueba real el modelo solo citaba la mitad de las veces.

**Evidencia:** 114 tests en verde; prueba real: "¿Qué hago si pincho una goma?" responde citando [pág. 7], "capital de Francia" queda fuera de alcance, y la consulta de una camioneta a Chile usa buscar_disponibilidad y cotizar.

![El chat en vivo citando el manual](img/e4-chat.png)

**Cómo lo explicaría:** Un chatbot que inventa es peor que no tener chatbot. Por eso cada dato sale de una herramienta o de un documento, y cada respuesta muestra de dónde salió: el usuario y yo podemos verificarlo. Cuando el modelo no citaba, no le pedí "por favor citá": lo hice obligatorio en el formato de salida y lo controla el código.

### Cómo lo cuento en la entrevista

**ES:** Lo dejé online en un día: RAG con citas, interfaz que muestra cómo decidió cada respuesta, y deploy gratuito con límites de uso. Cuando vi en la prueba real que el modelo no citaba siempre, lo resolví en el esquema y no en el prompt, y cuando Groq se quedó sin cupo, sumé un segundo modelo de respaldo.

**EN:** I shipped it in a day: RAG with citations, a UI that shows how each answer was produced, and a free deployment with usage limits. When real tests showed the model didn't always cite its sources, I enforced it in the output schema instead of the prompt, and when Groq hit its rate limit I added a second fallback model.

## L06 · Herramientas de escritura: reservas con confirmación e idempotencia

**Qué construí:** el asistente ya puede dejar una reserva pendiente de aprobación, en dos pasos: `preparar_reserva` valida los datos, re-verifica que el auto siga libre y devuelve un borrador con el total; `crear_reserva` lo convierte en reserva solo si el cliente confirmó. Además, el agente corre en paralelo las lecturas de un mismo turno, con timeout, y un bug en una herramienta vuelve como dato en vez de cortar la conversación.

**Decisión y trade-off:** la confirmación se controla en código, con una puerta de escritura: una escritura por turno, nunca en el mismo pedido en que se creó el borrador y solo con un sí claro del cliente. El id del borrador es un hash de los datos, así el sí queda atado a esos datos exactos y repetir la llamada (por un reintento o un fallback de proveedor) no duplica la reserva. A cambio, la regla es conservadora: ante un “sí, pero…” vuelve a preguntar. Descarté confiar solo en el prompt y un campo `confirmado` que el modelo podría completar solo.

**Evidencia:** `python -m pytest -q` en verde con 32 tests nuevos (`tests/test_reservas.py` y `tests/test_agente_escritura.py`): diez confirmaciones simultáneas crean una sola reserva, un borrador vencido se rechaza y, si el proveedor se cae después de escribir, el reintento con otro proveedor devuelve la misma reserva.

**Cómo lo explicaría:** Leer datos es barato si sale mal; escribir no. Por eso el asistente nunca reserva en el primer mensaje: arma un borrador, se lo muestra al cliente y espera un sí explícito. Esa regla no depende de que el modelo se porte bien: la controla el código. Y como en sistemas reales todo se reintenta (un timeout, un proveedor caído, un doble clic), cada reserva tiene una clave única que evita duplicados. Lo probé con tests que simulan justamente esos fallos.

## L07 · Persistencia: reservas y conversaciones en SQLite

**Qué construí:** pasé la flota, las reservas, los borradores y las conversaciones a una base SQLite con una capa de acceso a datos (`asistente/base.py`), migraciones numeradas y reglas en el esquema. Ahora una reserva hecha en el chat sobrevive a un reinicio y las herramientas dejan de ofrecer un auto que alguien acaba de reservar.

**Decisión y trade-off:** elegí SQLite (cero infraestructura, viene con Python) con transacciones `BEGIN IMMEDIATE` en lugar del candado en memoria, que solo servía con un proceso. Descarté seguir con JSON (dos escrituras a la vez pierden datos) y, por ahora, Postgres gestionado (otra cuenta y secretos que la demo no necesita). El costo: en Vercel la base vive en `/tmp` de cada instancia y no es permanente; para un cliente real el siguiente paso es Turso o Postgres, y solo cambia la capa de datos.

**Evidencia:** `python -m pytest -q` con todos los tests en verde. Los de L06 pasaron salvo uno, que asumía que cada registro tenía su propia memoria: lo ajusté para que use una base temporal propia y `python -m scripts.ver_base`:

    Base: .../datos/rentadora.db (esquema versión 2)
      autos             8 filas
      reservas          6 filas
    Reservas de la demo (sin los días bloqueados de la semilla):
      R-3F9A1C2E  A02  2026-12-10  2026-12-14  pendiente_de_aprobacion

**Cómo lo explicaría:** El asistente ya no se olvida de nada cuando se reinicia. Lo importante no fue cambiar dónde se guarda, sino garantizar que dos clientes no puedan reservar el mismo auto a la vez: verificar y reservar pasan dentro de una misma transacción, y la base rechaza datos imposibles aunque un bug se saltee la validación. Lo probé con tests que simulan un reinicio y con diez confirmaciones simultáneas. Y soy claro con el límite: la demo serverless no es una base permanente, y sé cuál es el próximo paso.

### Cómo lo cuento en la entrevista

**ES:** Pasé el estado del chatbot de memoria a SQLite sin cambiar su comportamiento: los tests de la iteración anterior fueron mi red de seguridad, y uno me avisó de un supuesto oculto (que cada registro tenía su propia memoria) que corregí. Para que la IA no pueda generar dobles reservas, la verificación y la escritura ocurren en una sola transacción y la base tiene reglas propias, así no dependo de que el modelo mande buenos argumentos. Lo entregué en commits chicos con CI en verde y dejé documentado en un ADR el límite de la demo serverless y cómo se resuelve.

**EN:** I moved the chatbot's state from memory to SQLite without changing its behavior: the previous iteration's tests were my safety net, and one of them flagged a hidden assumption (each registry having its own memory) that I fixed. That was my validation. To make sure the AI can't create double bookings, the availability check and the write happen in a single transaction, and the database enforces its own constraints, so I don't rely on the model sending good arguments. I shipped it in small commits with green CI and documented in an ADR the limits of the serverless demo and how to solve them.

## L08 · Embeddings y búsqueda semántica a mano

**Qué construí:** un laboratorio (`exploracion/embeddings.py`) que convierte en vectores las políticas y el manual de la rentadora y busca la ficha más parecida a una pregunta con similitud coseno escrita a mano en numpy, sin base vectorial. Funciona con Gemini en la nube o con EmbeddingGemma local en Ollama, y mide casos donde la similitud engaña.

**Decisión y trade-off:** mantuve `gemini-embedding-001` en el producto (free tier, índice ya hecho y umbral calibrado) y dejé EmbeddingGemma como plan B local para clientes que no pueden mandar datos afuera. Descarté por ahora `gemini-embedding-2`: es mejor para imágenes, pero obliga a reindexar y recalibrar sin una mejora medida. Quedó en el ADR 0011.

**Evidencia:** salida de `python -m exploracion.embeddings --trampas`:

    Modelo: gemini-embedding-001. Similitud coseno entre dos frases:
    
      0.970  [negación]
             Se puede fumar dentro del auto.
             No se puede fumar dentro del auto.
      0.980  [otro número]
             El alquiler incluye 300 km por día.
             El alquiler incluye 500 km por día.
      0.982  [antes o después]
             Cancelación sin cargo hasta 48 horas antes del retiro.
             Cancelación sin cargo hasta 48 horas después del retiro.
      0.930  [un dato cambia la regla]
             La garantía se deja con tarjeta de crédito.
             La garantía se deja con tarjeta de débito.
      0.885  [paráfrasis correcta]
             ¿Puedo llevar a mi perro?
             Se aceptan mascotas con jaula o funda protectora.
      0.765  [misma palabra, otro tema]
             ¿Puedo llevar a mi perro?
             El perro de la oficina se llama Toto.

**Cómo lo explicaría:** Un embedding es la ubicación de un texto en un mapa de significados: sirve para encontrar "mascotas" cuando alguien pregunta por su perro. Pero mide de qué habla un texto, no si es cierto: en mis pruebas, "se puede fumar" y "no se puede fumar" quedaron casi pegadas. Por eso en el asistente la búsqueda solo trae candidatos: hay un umbral para decir "no sé", se combina con búsqueda por palabras, el modelo cita la fuente y los datos exactos (precios, disponibilidad) salen del sistema, no de la similitud.

### Cómo lo cuento en la entrevista

**ES:** Antes de confiar en el RAG que ya tenía online, abrí la caja: reimplementé la búsqueda con numpy y medí casos trampa. Descubrí que frases contrarias quedan casi tan cerca como una paráfrasis correcta, así que validé que el sistema no dependa solo de la similitud: umbral, búsqueda híbrida, citas y datos exactos por herramientas. Lo entregué como un módulo aparte con 16 tests sin red y dejé la decisión del modelo en un ADR.

**EN:** Before trusting the RAG I already had online, I opened the box: I reimplemented the search with numpy and measured tricky cases. Opposite sentences ended up almost as close as a correct paraphrase, so I made sure the system doesn't rely on similarity alone: a relevance threshold, hybrid search, citations, and exact data coming from tools. I shipped it as a separate module with 16 offline tests and documented the model choice in an ADR.

## L09 · Ingesta de documentos: PDF, chunking y metadatos

**Qué construí:** un generador de un PDF de práctica armado como los reales (texto corrido, encabezado, pie de página y una tabla) y un laboratorio (`exploracion/chunking.py`) que lo extrae con pypdf conservando la página, saca el ruido de maquetación y lo corta de cuatro formas, con metadatos de fuente, páginas y sección en cada fragmento.

**Decisión y trade-off:** medí cuántos fragmentos cortan oraciones, mezclan secciones o cruzan páginas, y qué datos clave quedan partidos. El producto sigue cortando por oraciones sin cruzar páginas porque el manual actual tiene una sección por página; para PDFs reales de clientes la elección es cortar por secciones y citar un rango de páginas. Descarté el tamaño fijo (parte reglas) y el chunking semántico (más caro, sin mejora medida). Quedó en el ADR 0012.

**Evidencia:** salida de `python -m exploracion.chunking`:

    PDF: folleto_rentadora.pdf | 8 páginas | título: Manual del cliente · Rentadora de autos de Bariloche
    Texto útil: 6115 caracteres | secciones encontradas: 11
    
    estrategia             frag.  prom.  cruzan pág.  mezclan secc.  cortan oración
    fijo                      15    407            7             11              14
    fijo_solapado             18    415            8             12              18
    oraciones_por_pagina      27    297            0             14               6
    secciones                 14    436            6              0               1
    
    ¿Cada dato quedó entero en algún fragmento?
      permiso notarial + 72 horas
          fijo=OK  fijo_solapado=OK  oraciones_por_pagina=OK  secciones=OK
      Pinchadura + auxilio
          fijo=OK  fijo_solapado=OK  oraciones_por_pagina=OK  secciones=OK
      ¿Puedo llevar mascotas? + jaula
          fijo=OK  fijo_solapado=OK  oraciones_por_pagina=OK  secciones=OK
      Lavado especial + 25.000
          fijo=OK  fijo_solapado=OK  oraciones_por_pagina=OK  secciones=OK

**Cómo lo explicaría:** La calidad de un RAG se decide antes de la búsqueda, cuando se preparan los documentos. Un PDF no tiene párrafos: tiene letras en posiciones, con encabezados y números de página en el medio. Por eso extraigo página por página para poder citar, saco lo que se repite en todas las hojas y corto respetando las secciones, para que una regla no quede separada de su excepción. No elegí la estrategia por intuición: la medí con un control automático de los datos que tienen que quedar enteros.

### Cómo lo cuento en la entrevista

**ES:** Mi RAG ya funcionaba con un PDF que yo mismo había generado, así que lo puse a prueba con uno armado como los reales. Comparé cuatro formas de cortar el documento y medí cuántos fragmentos partían oraciones, mezclaban secciones o perdían un dato clave. Con esos números documenté cuándo conviene cada estrategia en un ADR, y dejé tests que fallan si un dato importante queda partido.

**EN:** My RAG already worked with a PDF I had generated myself, so I stress-tested it with one laid out like real-world documents. I compared four chunking strategies and measured how many chunks split sentences, mixed sections or lost a key fact. With those numbers I documented in an ADR when each strategy makes sense, and I added tests that fail if an important fact gets split.

## L10 · Base vectorial: indexar y recuperar

**Qué construí:** los fragmentos del manual cargados en una base vectorial (Qdrant en modo local, sin servidor) con su página y sección como metadatos, y un comando que muestra los fragmentos más parecidos a cualquier pregunta, con puntaje, filtros por sección o página y umbral. Más un chequeo de que la base devuelve lo mismo que la búsqueda exacta hecha a mano.

**Decisión y trade-off:** elegí Qdrant local porque tiene filtros completos y el mismo código sirve después contra un servidor o su nube gratis. Descarté sqlite-vec (todavía no llegó a la versión 1), Chroma (su nube se está cerrando) y pgvector (el proyecto no usa Postgres). No la puse todavía en la demo pública: en Vercel el disco es efímero y con 21 fragmentos la búsqueda actual alcanza. Los vectores se regeneran desde indice.json, así que cambiar de base no me ata a un proveedor.

**Evidencia:** `python -m rag.vectorial 'Se me pinchó una goma en la ruta 40' --k 5 --comparar` muestra el top-5 con página y sección y termina en "Búsqueda exacta a mano vs Qdrant: coinciden". `python -m pytest tests/test_vectorial.py -q`: 11 tests en verde, sin internet.

**Cómo lo explicaría:** Un asistente que responde con documentos primero tiene que encontrar el pedazo correcto, y eso lo hace una base vectorial: guarda el significado de cada fragmento como números y devuelve los más parecidos a la pregunta. Le sumé filtros por metadatos, que es donde entran las reglas del negocio: en una clínica, solo la sede del paciente; en un estudio, solo los expedientes de ese cliente. Antes de conectar la búsqueda al modelo, la inspecciono sola: miro si la página correcta aparece arriba y si los puntajes separan bien. Si la búsqueda falla, ningún prompt lo arregla, así que la mido aparte.

## L11 · Respuestas con citas y RAG como herramienta del agente

**Qué construí:** conecté la base vectorial al agente: buscar en el manual es una herramienta que el modelo usa solo cuando hace falta, y devuelve cada fragmento con su cita [pág. N]. Si no hay evidencia, la herramienta lo dice explícito y el asistente responde que no lo encuentra. Después de cada respuesta, el código verifica que toda página citada se haya recuperado; si no, la respuesta se reemplaza por una negativa honesta y se deriva a una persona.

**Decisión y trade-off:** verifiqué las citas en código y no solo en el prompt, porque el asistente cambia de modelo con el fallback y algunos modelos chicos inventan páginas. Ante una cita inventada elegí bloquear y derivar, no quitar la cita ni reintentar: en una rentadora, un dato falso sobre franquicias cuesta más que una consulta derivada. Descarté las citas nativas de Claude y Gemini para no atarme a un proveedor. Costo conocido: si el agente cita una página de un turno anterior sin volver a buscar, se bloquea.

**Evidencia:** `python -m rag.recuperar '¿Puedo alquilar una moto de nieve?'` responde «Sin evidencia». `python -m pytest tests/test_citas.py -q`: 11 tests en verde, sin internet, incluido uno donde el agente cita una página inventada y la respuesta se reemplaza por la negativa.

**Cómo lo explicaría:** Un asistente con documentos tiene que responder como alguien que estudió con el libro abierto: dice en qué página lo leyó y, si no está, dice que no está. Le di al agente la búsqueda como herramienta, así decide cuándo buscar y puede intentar con otras palabras. Pero no confío solo en que el modelo obedezca: el sistema comprueba que cada página citada sea una que realmente se buscó, y si no, no muestra la respuesta. Sirve igual para una clínica, un estudio contable o una aseguradora: un dato sin respaldo no llega al cliente.

## L12 · RAG avanzado: búsqueda híbrida, reranking y comparación

**Qué construí:** la búsqueda del agente en el manual ahora combina dos buscadores: uno por significado (embeddings en Qdrant) y otro por palabras exactas (BM25), fusionados con RRF. Sumé un reranker opcional con un LLM que lee la pregunta y cada candidato y les pone una nota de 0 a 3, con fallback a la híbrida si falla. Y un script que compara los cuatro modos con 18 preguntas escritas como clientes.

**Decisión y trade-off:** fusioné con RRF (posiciones) y no sumando puntajes, porque el coseno y BM25 no están en la misma escala. Mantuve el coseno como puerta de evidencia: RRF solo ordena, y si decidiera él, BM25 colaría respuestas para preguntas que no están en el manual. El reranking queda opcional porque suma una llamada al modelo por búsqueda; descarté por ahora un cross-encoder local (dependencia pesada) y una API de reranking paga, y lo dejé en un módulo aislado para cambiarlo.

**Evidencia:** `python -m scripts.comparar_busquedas --detalle` (salida completa en docs/evidencia/l12-comparacion.txt). Acierto@3: 15/15 en los cuatro modos. MRR: 0,97 denso, 0,93 bm25 y 1,00 híbrido. Fuera del manual, quedó sin resultados 1 de 3 en denso y en híbrido, y 0 de 3 en bm25. El reranker no respondió ninguna de las 18 veces: su fila repite la de la híbrida y no prueba una mejora. `python -m pytest tests/test_hibrida.py -q`: 17 tests sin red.

**Cómo lo explicaría:** La búsqueda por significado entiende cuando el cliente dice «se me reventó una goma» en vez de «pinchadura», pero se pierde los códigos de reserva y los nombres propios; la búsqueda por palabras hace justo lo contrario. Combiné las dos, y para cuando hace falta más precisión sumé un segundo paso donde un modelo lee los mejores candidatos con la pregunta al lado. No lo decidí por intuición: armé un set de preguntas con respuesta conocida y medí cada variante contra la versión anterior. Sirve igual para un e-commerce con códigos de producto, un estudio jurídico con números de artículo o un SaaS con códigos de error.

## L13 · Evaluar el RAG: set propio, rúbrica y un cambio por vez

**Qué construí:** un sistema de evaluación para el RAG del asistente: 20 preguntas nuevas con respuesta y páginas conocidas (directas, de varias secciones, con otras palabras y sin respuesta en el manual), un runner que responde igual que en producción y califica cada respuesta, y un reporte de una página que dice si cada falla es de búsqueda o de respuesta. Cada corrida queda guardada y se compara con la anterior pregunta por pregunta.

**Decisión y trade-off:** califiqué con reglas en código (datos clave y páginas citadas) y no con un LLM juez: es gratis, instantáneo y siempre da lo mismo, a cambio de falsos negativos cuando el modelo escribe un dato de otra forma, que resuelvo leyendo las filas que fallan. Usé preguntas nuevas y no las 18 de L12, porque con esas elegí el modo de búsqueda y evaluar con ellas habría inflado el resultado. Descarté por ahora Ragas: suma dependencias y un juez sin calibrar, y mi caso necesita algo muy concreto (citas de página y decir «no lo sé»).

**Evidencia:** `python -m evals.rag.correr --modo hibrido` (reporte completo en docs/evidencia/l13-reporte-rag.md). Línea base: 7/20 ok con el criterio estricto (directas 4/8, multi-sección 1/4, parafraseadas 2/4, sin respuesta 0/4). El dato fue correcto en 14 de las 16 con respuesta. Las 4 sin respuesta dijeron que no tenían la información, pero el evaluador no reconoció la frase «no tenemos»: es un falso negativo de la regla. Fallas: 1 de recuperación (P01: no trajo la página 9), 11 de generación (por ejemplo D02: dato correcto sin citar la página) y 1 de proveedor. Un cambio por vez, denso en vez de híbrido: 8/20, con D02, M03 y N04 arregladas y P02 y P04 rotas; hubo 3 fallas de proveedor, así que la comparación no es concluyente. `python -m pytest tests/test_evals_rag.py -q`: 15 tests sin red.

**Cómo lo explicaría:** Antes de mejorar un asistente con documentos hay que poder medirlo, y medirlo bien: armé un examen de 20 preguntas con la respuesta correcta y la página que la respalda, incluidas preguntas que no tienen respuesta, porque ahí es donde un asistente inventa. El sistema me dice para cada falla si el problema fue que no encontró la página o que, teniéndola, respondió mal: son arreglos distintos. Cambio una cosa por vez y comparo pregunta por pregunta, no solo el promedio. Sirve igual para una prepaga con su reglamento, un estudio contable con normativa o un software con su documentación.

## L14 · Memoria del agente: resumen del historial y preferencias con consentimiento

**Qué construí:** memoria para el asistente en dos niveles. Corto plazo: cuando una conversación se alarga, los mensajes viejos se resumen con el modelo y quedan los últimos tal cual, así el asistente no vuelve a preguntar lo que el cliente dijo al principio. Largo plazo: preferencias de una lista cerrada (transmisión, silla de bebé, categoría, idioma) que solo se guardan si el cliente acepta, vencen a los 180 días y se pueden ver y borrar por la API.

**Decisión y trade-off:** elegí resumen incremental más los últimos 6 mensajes textuales en vez de mandar todo el historial (el costo y la latencia crecían en cada turno) o de solo recortar (se perdía lo del principio). El precio es una llamada extra cada vez que se compacta y un resumen que puede perder detalle; por eso ninguna acción depende de él: las reservas siguen saliendo del borrador validado y de la confirmación explícita. Descarté que el modelo decida solo qué recordar: es más flexible, pero puede guardar datos sensibles o instrucciones inyectadas.

**Evidencia:** `python -m pytest tests/test_memoria.py -q`: 17 tests sin red (consentimiento, vencimiento, olvido, cascada y redacción). Demo con el modelo real en docs/evidencia/l14-memoria.txt: el dato «4 adultos y un bebé» del primer mensaje se usa en el quinto aunque ya salió de la ventana. Resumen guardado: «Cliente: 4 adultos + bebé, destino Villa La Angostura». El proveedor no quedó anotado en la evidencia.

**Cómo lo explicaría:** Un modelo de lenguaje no recuerda nada entre mensajes: la memoria es una decisión sobre qué información le mando en cada turno. Separé tres cosas que suelen mezclarse: lo que se habló en esta charla (que resumo cuando crece), lo que el cliente quiere que recordemos (solo con su permiso, con vencimiento y con opción de borrarlo) y el estado de un trámite, como una reserva, que vive en la base y nunca se deduce de un resumen. Sirve igual para un gimnasio que recuerda el horario preferido de un socio, una clínica que recuerda por qué canal avisar un turno o una tienda online que recuerda el talle.

## L15 · Humano en el medio: aprobación de reservas y decisiones seguras de reintentar

**Qué construí:** el circuito completo de aprobación. Las reservas que deja el asistente quedan en pausa, guardadas en la base, hasta que una persona las aprueba o las rechaza con un motivo desde una bandeja (un comando que lista las pendientes, la más vieja primero). Cada decisión queda auditada (qué, quién, cuándo y por qué), y el cliente puede preguntarle al asistente, o a la API, en qué estado está su reserva con su código.

**Decisión y trade-off:** la pausa vive en la base y no en un proceso que espera: sobrevive a reinicios y funciona aunque la decisión llegue horas después. Hice la decisión segura de reintentar con cuatro capas (misma decisión devuelve lo mismo, una contraria es un conflicto, UPDATE condicional y una sola decisión por reserva en el esquema), y aprobar re-verifica la fecha de retiro. Descarté exponer aprobar en la API pública porque la demo no tiene login, y descarté usar un framework de interrupciones (LangGraph o Temporal) antes de tener clara la lógica del negocio. El costo: una reserva pendiente retiene el auto, así que falta un vencimiento automático.

**Evidencia:** `python -m pytest tests/test_aprobaciones.py -q`: 15 tests sin red (reintento, conflicto, diez decisiones simultáneas con una sola ganadora, re-verificación de la fecha, auditoría y lo que ve el cliente sin datos personales). Recorrido real en docs/evidencia/l15-bandeja.txt: aprobar dos veces la misma reserva no cambia nada la segunda vez: «R-54B8801E ya estaba aprobada (decidió jaime): no cambié nada».

**Cómo lo explicaría:** Un agente puede proponer, pero hay acciones que no conviene que haga solo: las que cuestan plata o son difíciles de deshacer. En esas, el agente deja todo preparado y una persona decide. Lo importante es que esa espera no dependa de que un programa quede abierto: el estado se guarda y se retoma cuando la persona decide, aunque sea al otro día. Y como en la vida real todo se repite (un doble clic, dos personas a la vez), cada decisión está hecha para que repetirla no rompa nada. Sirve igual para los reembolsos de una tienda online, las excepciones de una clínica o los pagos a proveedores de un estudio contable.

## L16 · Context engineering avanzado: tokens, caché y costo por conversación

**Qué construí:** un medidor que suma, en cada mensaje, los tokens que el agente manda y recibe en todas sus vueltas, cuántos salieron del caché del proveedor y cuánto costaría en la API paga, con una tabla de precios con fecha de verificación. Ordené el prompt para que lo estable vaya primero y le di al historial un presupuesto de tokens además del tope de mensajes.

**Decisión y trade-off:** mido con el usage real que devuelve cada proveedor en vez de estimar con un tokenizador: es lo que se factura e incluye el caché, pero solo existe después de la llamada; para decidir antes (compactar o no) uso una estimación de 4 caracteres por token, sin sumar dependencias. Descarté la compactación del lado del servidor de Anthropic y OpenAI porque el asistente cambia de proveedor con el fallback. El costo de compactar es que invalida el caché una vez, por eso se compacta poco y de a mucho.

**Evidencia:** `python -m pytest tests/test_costos.py -q`: 11 tests sin red (lectura de usage con y sin caché, suma de todas las vueltas, prefijo idéntico entre días y presupuesto de tokens). Corrida real en docs/evidencia/l16-costos.txt con Groq: la corrida se cortó en el segundo turno por el límite del plan gratuito. Quedó medido solo el primero: 2 llamadas, 4.317 tokens de entrada, 0 del caché y 256 de salida. El ahorro por caché no está demostrado.

**Cómo lo explicaría:** En un agente, cada paso vuelve a mandarle al modelo todo lo anterior, así que lo que más se paga es lo que entra, no lo que sale. Primero medí cuánto entra en cada mensaje y cuánto se reutiliza del caché del proveedor, con los números que el proveedor factura. Con eso ordené el prompt para que la parte fija vaya primero y se cobre con descuento, y puse un presupuesto al historial para que una conversación larga no se dispare. Sirve igual para el bot de turnos de una clínica, el soporte de un software o la atención de una tienda online: antes de prometer un costo por conversación, lo mido.

## L17 · MCP: servidor con las herramientas del negocio

**Qué construí:** un servidor MCP con el SDK oficial de Python que publica las herramientas de consulta del asistente (disponibilidad, cotización, políticas, manual y estado de una reserva), un recurso con las políticas y un prompt para cotizar un viaje. Lo conecté a Claude Code y lo usé en lenguaje natural: el modelo descubre las herramientas solo y los precios los calcula mi código.

**Decisión y trade-off:** el servidor no duplica lógica: cada herramienta MCP llama a la misma función que usa el agente del chat, así que hay una sola lógica y dos puertas. Expuse solo lectura: crear una reserva fuera del agente se saltearía la confirmación del cliente y la aprobación humana. Elegí stdio (local, sin red ni puertos) y dejé Streamable HTTP con OAuth 2.1 para cuando haya un consumidor remoto real.

**Evidencia:** `python -m pytest tests/test_servidor_mcp.py -v`: 7 tests que hablan el protocolo con un cliente en memoria (solo herramientas de lectura, esquemas generados desde los tipos, errores del negocio como isError, argumentos inválidos rechazados, resource y prompt). Salida en docs/evidencia/l17-mcp.txt.

**Cómo lo explicaría:** MCP es un estándar para que cualquier aplicación de IA use las herramientas de un negocio sin una integración a medida para cada una, como un USB-C para la IA. Tomé las herramientas que ya usaba mi agente y las publiqué como servidor MCP, sin copiar código: hoy las uso desde Claude Code y mañana las podría usar el equipo desde Claude Desktop u otro agente. Decidí exponer solo consultas, porque las reservas necesitan confirmación y aprobación de una persona. Lo mismo serviría para la agenda de una clínica, el stock de una tienda online o los vencimientos de un estudio contable.

**Cómo lo cuento en la entrevista:** No me quedé en el tutorial: leí la especificación vigente de MCP (la 2026-07-28, que eliminó las sesiones), elegí qué exponer con criterio de mínimo privilegio y validé el servidor con tests que hablan el protocolo de verdad antes de conectarlo a Claude Code. Entregué algo chico y funcionando, documentado en un ADR, y dejé anotado qué haría para publicarlo por HTTP con OAuth.

*In English:* I didn't stop at the tutorial: I read the current MCP specification (2026-07-28, which removed sessions), chose what to expose following least privilege, and validated the server with tests that speak the real protocol before connecting it to Claude Code. I shipped something small and working, documented in an ADR, with a clear next step to publish it over HTTP with OAuth.

## L18 · MCP: cliente propio y servidor externo

**Qué construí:** convertí mi agente en un host MCP. Un cliente propio lanza por stdio mi servidor de herramientas y un servidor externo oficial (hora y zonas horarias), descubre sus herramientas, las traduce al formato de function calling del modelo con un prefijo por servidor y rutea cada pedido al servidor correcto. Un interruptor elige entre las funciones directas y MCP.

**Decisión y trade-off:** la seguridad vive en el host: una lista de permitidas por servidor (el servidor de hora ofrece tres herramientas y solo dejo pasar dos), las reservas nunca pasan por MCP y el servidor externo corre en su propio entorno, con la versión fijada y sin ninguna clave. Por defecto el agente sigue usando las funciones directas: por MCP cada llamada lanza un proceso y es más lenta, y para herramientas que viven en el mismo programa no suma nada. MCP queda para cuando hay otros consumidores o servidores de terceros.

**Evidencia:** `python -m scripts.probar_mcp` muestra el menú con prefijos (7 herramientas de 2 servidores), una herramienta no permitida bloqueada antes de llegar al servidor y un error del negocio que atraviesa el protocolo como isError (docs/evidencia/l18-mcp.txt). `python -m pytest tests/test_cliente_mcp.py -v`: 9 tests con servidores en memoria, sin red, incluido el agente completo usando MCP con un modelo falso. Con el modelo real, una pregunta mixta (hora en Bariloche y SUV libres) usó una herramienta de cada servidor y respondió en 3,3 s; Gemini dio 503 y el respaldo pasó solo a Groq.

**Cómo lo explicaría:** MCP permite que un asistente use herramientas de distintos sistemas sin una integración a medida para cada uno. Mi agente ahora puede conectar servidores MCP, propios o de terceros, y mostrarle al modelo un único menú. Lo difícil no es conectar, es hacerlo seguro: un servidor ajeno puede traer herramientas inesperadas o texto que intenta manipular al modelo. Por eso el agente decide qué herramientas acepta, aísla a cada servidor y nunca le da acceso a mis claves. Lo mismo serviría para que el asistente de un estudio contable consulte su sistema de vencimientos y un calendario de feriados público.

**Cómo lo cuento en la entrevista:** Usé la IA para escribir el cliente, pero lo validé con tests que hablan el protocolo de verdad (incluido uno que prueba que una herramienta no permitida nunca llega al servidor) y medí el costo: por MCP es más lento, así que lo dejé detrás de un interruptor y documenté por qué en un ADR. Entregué algo chico y funcionando, y anoté los próximos pasos (huella del catálogo, conexiones persistentes).

*In English:* I used AI to help write the client, but I validated it with tests that speak the real protocol (including one proving that a non-allowed tool never reaches the server) and I measured the cost: going through MCP is slower, so I put it behind a feature flag and documented why in an ADR. I shipped something small and working, and wrote down the next steps (catalog fingerprinting, persistent connections).

## L19 · Cierre: README final, demo al día y versión 1.0.0

**Qué construí:** la presentación del proyecto. Revisé cada capacidad contra su evidencia, reescribí el README para que se entienda en 30 segundos, grabé un GIF del chat real con un script, actualicé la demo y publiqué la versión 1.0.0.

**Decisión y trade-off:** publiqué el resultado de la evaluación tal como salió, 7 de 20 con el criterio estricto, y expliqué dónde falla. Descarté mostrar solo el número que más me favorece (14 de 16 datos correctos). También saqué del README n8n y Docker, que figuraban desde el primer día y no existen en el repo. El costo es una portada menos llamativa; la ganancia es que puedo defender cada línea.

**Evidencia:** release v1.0.0, `docs/img/demo.gif` (se regenera con `python -m scripts.grabar_demo`) y la versión en https://asistente-rentadora-demo.vercel.app/salud.

**Cómo lo explicaría:** Terminar un proyecto es también decir qué hace y qué no. Hice un inventario: por cada frase del README busqué un test, una medición o un archivo que la probara. Lo que no tenía prueba lo saqué o lo escribí como límite. Encontré una demo tres versiones atrasada y dos mediciones que no habían terminado. Haría lo mismo antes de entregarle un asistente a una clínica o a un estudio contable.

## Historia del proyecto

Empezó como un prompt con las políticas de una rentadora de autos y diez casos difíciles para ponerlo a prueba.
Después sumó herramientas: el modelo pide un precio y el código lo calcula.
Para la primera demo online sumé una API, una búsqueda sobre el manual con página citada y un chat web.
Con eso funcionando volví atrás a entender y mejorar cada parte: embeddings, cortes del documento, base vectorial y búsqueda híbrida.
La verificación de citas cambió el enfoque: dejé de pedirle al modelo que no inventara y pasé a comprobarlo en código.
Las reservas trajeron los problemas de un sistema real: confirmación, duplicados, dos personas a la vez y aprobación humana.
Con la evaluación descubrí que el dato solía estar bien y que lo que más fallaba era la cita.
MCP cerró el círculo: las mismas herramientas se pueden usar desde otras aplicaciones, con permisos acotados.
Lo construí con Claude Code, en entregas chicas con tests, CI y una decisión escrita para cada cambio importante.
Me llevo una regla para el próximo: medir antes de afirmar.
