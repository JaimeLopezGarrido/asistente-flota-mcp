# Borrador de post: versión 1.0.0

Estado: borrador. Publicar después de la release, con docs/img/demo.gif adjunto.

---

Terminé un asistente de atención para una rentadora de autos. Cotiza, responde con el manual y muestra la página de donde sale cada dato.

Lo que más me enseñó no fue el modelo, sino todo lo que va alrededor:

1. Los precios los calcula el código. El modelo entiende el pedido, no hace las cuentas.
2. Si cita una página que no consultó, la respuesta no sale: pasa a una persona.
3. Las reservas las aprueba alguien. Nada se confirma solo.

También lo medí. En 20 preguntas de prueba, 7 pasan mi criterio estricto: dato correcto y cita completa. El dato solo estuvo bien en 14 de las 16 que tenían respuesta. O sea que lo próximo a mejorar son las citas, y sin medirlo no lo habría visto.

Los datos son ficticios. La demo y el código son públicos:
https://asistente-rentadora-demo.vercel.app
https://github.com/JaimeLopezGarrido/asistente-flota-mcp

¿Cómo miden ustedes si un asistente responde bien?

#IA #Python #RAG #AIEngineering
