# Evaluación del RAG, 2026-12-01 12:08

- Nota: línea base: modo hibrido de L12, k=3
- Recuperación que respondió: hibrido: 19, sin evidencia: 1
- Proveedores: groq: 19, ninguno: 1

| tipo | n | ok | cobertura | correctitud (0-2) | soporte (0-2) |
|---|---|---|---|---|---|
| directa | 8 | 4 | 1.00 | 2.00 | 1.00 |
| multi_seccion | 4 | 1 | 1.00 | 1.50 | 1.00 |
| parafraseada | 4 | 2 | 0.75 | 1.50 | 1.00 |
| sin_respuesta | 4 | 0 | 0.25 | 0.00 | 2.00 |
| total | 20 | 7 | 0.80 | 1.40 | 1.20 |

## Dónde están las fallas

- Recuperación: 1; generación: 11; proveedor: 1; citas bloqueadas: 0

| id | falla | esperadas | recuperadas | c | s | respuesta |
|---|---|---|---|---|---|---|
| D01 | generacion | 10 | 10 3 11 | 2 | 0 | La garantía que bloqueamos en la tarjeta de crédito es de $500.000. Se libera dentro de los 7 días hábiles pos |
| D02 | generacion | 8 | 7 8 11 | 2 | 0 | El alquiler incluye 300 km por día. Si superás ese límite, se cobra $450 por cada km adicional. |
| D04 | generacion | 11 | 11 8 8 | 2 | 0 | Sí, podés llevar mascotas con jaula o funda protectora para el asiento. Se cobra un cargo fijo de limpieza de  |
| D08 | generacion | 10 | 10 8 4 | 2 | 0 | Los reintegros por cancelación anticipada se hacen por el mismo medio de pago en hasta 10 días hábiles. |
| M02 | generacion | 11 8 | 8 8 11 | 2 | 1 | Con tu perro te cobramos un cargo fijo de limpieza de $40.000 (P5). Si el auto vuelve con pelos sin la jaula o |
| M03 | generacion | 7 9 | 9 9 7 | 2 | 1 | El arreglo lo paga el cliente, hasta $30.000. La cobertura extra para reducir la franquicia cuesta $12.000 por |
| M04 | proveedor | 8 10 | 8 11 10 | 0 | 0 |  |
| P01 | recuperacion | 9 | 11 7 10 | 0 | 0 | Lamento lo que pasó. Si estás en un lugar seguro, te paso con una persona del equipo para que te indique los p |
| P03 | generacion | 8 | 8 11 8 | 2 | 0 | Si el tanque no está lleno al devolver el auto, se cobrará el combustible que falta más un cargo de servicio d |
| N01 | generacion | - | 2 11 11 | 0 | 2 | No tenemos información sobre motorhomes o casas rodantes. Puedo derivarte a un miembro del equipo que te ayude |
| N02 | generacion | - | 3 3 11 | 0 | 2 | No tenemos esa información. Te lo dejo con un miembro de nuestro equipo. |
| N03 | generacion | - | 11 11 6 | 0 | 2 | No tenemos esa información en nuestras políticas ni manual. Te lo verifico con un miembro del equipo. |
| N04 | generacion | - | - | 0 | 2 | No tenemos esa información. Te lo puedo pasar a un agente del equipo. |
