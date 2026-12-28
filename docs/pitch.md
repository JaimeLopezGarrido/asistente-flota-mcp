# Pitch de 60 segundos

## Español

Una rentadora chica contesta todos los días las mismas preguntas, y un chatbot que inventa un precio le trae más problemas de los que resuelve. Construí un asistente que cotiza, responde con el manual y muestra la página de donde salió cada dato. Está online y se puede probar.

La decisión más importante fue no confiar en que el modelo se porte bien. Los precios los calcula el código, y si el modelo cita una página que nunca consultó, esa respuesta no llega al cliente: se deriva a una persona. Las reservas también las aprueba una persona.

Lo medí con veinte preguntas. El dato fue correcto en catorce de las dieciséis que tenían respuesta, pero con mi criterio estricto, que exige también la cita completa, pasan siete. Eso me dice qué arreglar primero.

Usé Claude Code para escribir buena parte del código; revisé, probé y documenté cada decisión. Para un cliente real faltan una base permanente y login.

## English

A small car rental company answers the same questions every day, and a chatbot that makes up a price creates more problems than it solves. I built an assistant that gives quotes, answers from the company manual, and shows the page behind each answer. It's live, so you can try it.

The key decision was not to trust the model to behave. Code calculates every price, and if the model cites a page it never retrieved, that answer doesn't reach the customer: it goes to a person instead. Bookings also need human approval.

I measured it with twenty questions. The facts were right in fourteen of the sixteen that had an answer, but only seven passed my strict test, which also requires a complete citation. That tells me what to fix first.

I used Claude Code to write much of the code, and I reviewed, tested and documented each decision. For a real client, it still needs a permanent database and a login.

## Si preguntan más

- **¿Por qué no usaste un framework?** Quería entender el ciclo del agente antes de delegarlo. El próximo proyecto usa LangGraph.
- **¿Qué harías distinto?** Armaría la evaluación al principio: habría visto antes el problema de las citas.
- **¿Qué parte escribiste vos?** Decir la verdad, y abrir un archivo que pueda explicar línea por línea.
