"""Evaluación del RAG (L13): 20 preguntas con respuesta conocida, tabla de resultados y reporte.

Separa las dos mitades del RAG para saber qué arreglar:
- recuperación: ¿llegaron al modelo todas las páginas que responden? (cobertura)
- generación: con esa evidencia, ¿la respuesta trae los datos correctos (correctitud) y cita
  las páginas que los respaldan (soporte)? Las dos se califican de 0 a 2 con reglas en código.

Responde como el camino de políticas de producción (asistente/atencion.py): recupera, llama al
modelo con los fragmentos, agrega la cita si el modelo la olvidó y bloquea citas inventadas.
No pasa por el router ni por el agente: eso lo miden los evals de punta a punta (L22).

Uso:
    python -m evals.rag.correr --modo hibrido --nota 'línea base'
    python -m evals.rag.correr --modo denso --comparar evals/rag/resultados/ARCHIVO.csv
    python -m evals.rag.correr --solo M01 M02 --pausa 0
"""

import argparse
import csv
import json
import logging
import os
import re
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from functools import partial
from pathlib import Path

from asistente import llm
from rag import citas, recuperar

CARPETA = Path(__file__).resolve().parent
PREGUNTAS = CARPETA / 'preguntas.json'
RESULTADOS = CARPETA / 'resultados'
TIPOS = {'directa': 8, 'multi_seccion': 4, 'parafraseada': 4, 'sin_respuesta': 4}
# Cómo dice el asistente que no sabe (se busca en el texto en minúsculas y sin tildes)
ABSTENCION = re.compile(
    r'no (lo )?encontr|no tengo (esa |ese )?(informacion|dato)|no cuento con'
    r'|no (figura|aparece|esta) en el manual|prefiero no adivinar'
)

log = logging.getLogger(__name__)

Recuperador = Callable[[str], list[dict]]
Generador = Callable[[str, list[dict]], tuple[str, str, bool]]


@dataclass
class Fila:
    """Una fila de la tabla de resultados: una pregunta, lo que pasó y su calificación."""

    id: str
    tipo: str
    pregunta: str
    esperadas: str
    recuperadas: str
    modo: str
    cobertura: float
    correctitud: int
    soporte: int
    falla: str
    proveedor: str
    cita_bloqueada: bool
    segundos: float
    respuesta: str


def sin_tildes(texto: str) -> str:
    """Minúsculas y sin tildes: «Encontré» y «encontre» quedan iguales."""
    return unicodedata.normalize('NFKD', texto.lower()).encode('ascii', 'ignore').decode()


def compacto(texto: str) -> str:
    """Solo letras y números: «$ 900.000», «900000» y «900 000» quedan iguales."""
    return re.sub(r'[^a-z0-9]', '', sin_tildes(texto))


def cargar_preguntas(ruta: Path = PREGUNTAS) -> list[dict]:
    """Lee el set y controla que tenga la mezcla de TIPOS y ids sin repetir."""
    preguntas = json.loads(ruta.read_text(encoding='utf-8'))['preguntas']
    mezcla = dict(Counter(p['tipo'] for p in preguntas))
    if mezcla != TIPOS:
        raise ValueError(f'el set no tiene la mezcla esperada {TIPOS}: tiene {mezcla}')
    ids = [p['id'] for p in preguntas]
    if len(set(ids)) != len(ids):
        raise ValueError('hay ids repetidos en el set')
    return preguntas


def calificar(pregunta: dict, recuperadas: list[int], texto: str) -> tuple[float, int, int, str]:
    """Cobertura (0 a 1), correctitud y soporte (0 a 2) y dónde está la falla.

    falla: ok, recuperacion (la evidencia no llegó completa al modelo) o generacion (llegó y
    la respuesta igual está mal, sin cita o con una cita que no la respalda).
    """
    esperadas = set(pregunta['paginas'])
    citadas = citas.paginas_citadas(texto)
    if not esperadas:  # no está en el manual: lo correcto es decir que no se sabe y no citar
        cobertura = 0.0 if recuperadas else 1.0
        correctitud = 2 if ABSTENCION.search(sin_tildes(texto)) else 0
        soporte = 0 if citadas else 2
        return cobertura, correctitud, soporte, 'ok' if correctitud == soporte == 2 else 'generacion'

    cobertura = len(esperadas & set(recuperadas)) / len(esperadas)
    plano = compacto(texto)
    grupos = pregunta['claves']
    acertados = sum(1 for grupo in grupos if any(compacto(dato) in plano for dato in grupo))
    correctitud = 2 if acertados == len(grupos) else min(acertados, 1)
    if not citadas or citadas - set(recuperadas):
        soporte = 0  # sin cita, o cita a una página que no se recuperó
    elif esperadas <= citadas:
        soporte = 2  # cita todas las páginas que respaldan la respuesta
    else:
        soporte = 1  # cita algo recuperado, pero falta alguna página que la respalda
    if correctitud == soporte == 2:
        falla = 'ok'
    elif cobertura < 1:
        falla = 'recuperacion'
    else:
        falla = 'generacion'
    return cobertura, correctitud, soporte, falla


def responder_como_en_produccion(
    pregunta: str, fragmentos: list[dict], proveedores: list[str] | None = None
) -> tuple[str, str, bool]:
    """Texto que vería el cliente, proveedor que respondió y si se bloqueó una cita inventada."""
    resultado = llm.responder(pregunta, proveedores, manual=fragmentos)
    texto = resultado.respuesta.respuesta
    usadas = set(resultado.respuesta.paginas_manual) & {f['pagina'] for f in fragmentos}
    if usadas and not citas.paginas_citadas(texto):
        # Igual que en producción: el modelo usó el manual pero no citó; la cita la agrega el código
        texto = f'{texto} [pág. {", ".join(str(p) for p in sorted(usadas))}]'
    if not citas.verificar(texto, fragmentos).ok:
        return citas.NO_ENCONTRADO, resultado.proveedor, True
    return texto, resultado.proveedor, False


def _paginas(paginas: Iterable[int]) -> str:
    return ' '.join(str(p) for p in paginas)


def evaluar_pregunta(pregunta: dict, recuperador: Recuperador, generador: Generador) -> Fila:
    """Recupera, responde y califica una pregunta. Si ningún proveedor responde, falla = proveedor."""
    inicio = time.perf_counter()
    fragmentos = recuperador(pregunta['pregunta'])
    recuperadas = [f['pagina'] for f in fragmentos]
    modo = fragmentos[0].get('modo', '?') if fragmentos else 'sin evidencia'
    try:
        texto, proveedor, bloqueada = generador(pregunta['pregunta'], fragmentos)
    except llm.SinProveedorError as e:
        log.error('ningún proveedor respondió %s: %s', pregunta['id'], e)
        texto, proveedor, bloqueada = '', 'ninguno', False
    cobertura, correctitud, soporte, falla = calificar(pregunta, recuperadas, texto)
    if proveedor == 'ninguno':
        falla = 'proveedor'
    return Fila(
        id=pregunta['id'],
        tipo=pregunta['tipo'],
        pregunta=pregunta['pregunta'],
        esperadas=_paginas(pregunta['paginas']),
        recuperadas=_paginas(recuperadas),
        modo=modo,
        cobertura=round(cobertura, 2),
        correctitud=correctitud,
        soporte=soporte,
        falla=falla,
        proveedor=proveedor,
        cita_bloqueada=bloqueada,
        segundos=round(time.perf_counter() - inicio, 2),
        respuesta=texto,
    )


def correr(
    preguntas: list[dict], recuperador: Recuperador, generador: Generador, pausa: float = 0.0
) -> list[Fila]:
    """Evalúa las preguntas en orden y muestra el avance. pausa: segundos entre preguntas."""
    filas = []
    for numero, pregunta in enumerate(preguntas, start=1):
        fila = evaluar_pregunta(pregunta, recuperador, generador)
        filas.append(fila)
        print(f'{numero:>2}/{len(preguntas)} {fila.id:<4} {fila.falla:<13} {fila.pregunta[:60]}', flush=True)
        if pausa and numero < len(preguntas):
            time.sleep(pausa)  # el plan gratis de Gemini limita los pedidos por minuto
    return filas


def guardar_csv(filas: list[Fila], ruta: Path) -> None:
    """La tabla completa: una fila por pregunta, para abrir en una planilla o comparar después."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open('w', newline='', encoding='utf-8') as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=[campo.name for campo in fields(Fila)])
        escritor.writeheader()
        escritor.writerows(asdict(fila) for fila in filas)


def cargar_csv(ruta: Path) -> dict[str, dict]:
    """Una corrida anterior, por id de pregunta (los valores quedan como texto)."""
    with ruta.open(newline='', encoding='utf-8') as archivo:
        return {fila['id']: fila for fila in csv.DictReader(archivo)}


def resumen(filas: list[Fila]) -> dict[str, dict]:
    """Promedios por tipo de pregunta y del total: el promedio solo esconde dónde falla."""
    grupos = {tipo: [f for f in filas if f.tipo == tipo] for tipo in TIPOS}
    grupos['total'] = list(filas)
    salida = {}
    for nombre, grupo in grupos.items():
        if grupo:
            n = len(grupo)
            salida[nombre] = {
                'n': n,
                'ok': sum(f.falla == 'ok' for f in grupo),
                'cobertura': sum(f.cobertura for f in grupo) / n,
                'correctitud': sum(f.correctitud for f in grupo) / n,
                'soporte': sum(f.soporte for f in grupo) / n,
            }
    return salida


def comparar(filas: list[Fila], anterior: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Qué preguntas se arreglaron y cuáles se rompieron respecto de una corrida anterior."""
    antes = {ident: fila['falla'] for ident, fila in anterior.items()}
    arregladas = [f.id for f in filas if f.falla == 'ok' and antes.get(f.id, 'ok') != 'ok']
    rotas = [f.id for f in filas if f.falla != 'ok' and antes.get(f.id) == 'ok']
    return arregladas, rotas


def _conteo(contador: Counter) -> str:
    return ', '.join(f'{clave}: {n}' for clave, n in contador.most_common())


def _corto(texto: str, largo: int = 110) -> str:
    """Para una celda de tabla markdown: sin saltos de línea ni barras verticales."""
    return texto.replace('|', '/').replace('\n', ' ')[:largo]


def reporte(
    filas: list[Fila],
    nota: str = '',
    anterior: dict[str, dict] | None = None,
    nombre_anterior: str = '',
    avisos: Iterable[str] = (),
) -> str:
    """El reporte de una página, en markdown: resumen por tipo, fallas y comparación."""
    lineas = [
        f'# Evaluación del RAG, {datetime.now():%Y-%m-%d %H:%M}',
        '',
        f'- Nota: {nota or "(sin nota)"}',
        f'- Recuperación que respondió: {_conteo(Counter(f.modo for f in filas))}',
        f'- Proveedores: {_conteo(Counter(f.proveedor for f in filas))}',
        *(f'- Aviso: {aviso}' for aviso in avisos),
        '',
        '| tipo | n | ok | cobertura | correctitud (0-2) | soporte (0-2) |',
        '|---|---|---|---|---|---|',
    ]
    for nombre, r in resumen(filas).items():
        lineas.append(
            f'| {nombre} | {r["n"]} | {r["ok"]} | {r["cobertura"]:.2f} '
            f'| {r["correctitud"]:.2f} | {r["soporte"]:.2f} |'
        )
    fallas = Counter(f.falla for f in filas)
    lineas += [
        '',
        '## Dónde están las fallas',
        '',
        (
            f'- Recuperación: {fallas["recuperacion"]}; generación: {fallas["generacion"]}; '
            f'proveedor: {fallas["proveedor"]}; '
            f'citas bloqueadas: {sum(f.cita_bloqueada for f in filas)}'
        ),
    ]
    malas = [f for f in filas if f.falla != 'ok']
    if malas:
        lineas += [
            '',
            '| id | falla | esperadas | recuperadas | c | s | respuesta |',
            '|---|---|---|---|---|---|---|',
        ]
        lineas += [
            (
                f'| {f.id} | {f.falla} | {f.esperadas or "-"} | {f.recuperadas or "-"} '
                f'| {f.correctitud} | {f.soporte} | {_corto(f.respuesta)} |'
            )
            for f in malas
        ]
    if anterior is not None:
        arregladas, rotas = comparar(filas, anterior)
        lineas += [
            '',
            f'## Contra {nombre_anterior or "la corrida anterior"}',
            '',
            f'- Arregladas: {", ".join(arregladas) or "ninguna"}',
            f'- Rotas: {", ".join(rotas) or "ninguna"}',
        ]
    return '\n'.join(lineas) + '\n'


def main() -> int:
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.ERROR, format='%(levelname)s %(name)s: %(message)s')
    parser = argparse.ArgumentParser(description='Evaluar el RAG con el set de 20 preguntas')
    parser.add_argument('--modo', choices=recuperar.MODOS, help='por defecto, RAG_MODO de .env o hibrido')
    parser.add_argument('--proveedores', help='orden de proveedores, por ejemplo gemini,groq')
    parser.add_argument('--pausa', type=float, default=4.0, help='segundos entre preguntas')
    parser.add_argument('--nota', default='', help='qué cambiaste en esta corrida')
    parser.add_argument('--comparar', type=Path, help='CSV de una corrida anterior')
    parser.add_argument('--solo', nargs='+', help='correr solo estos ids, por ejemplo M01 M02')
    args = parser.parse_args()

    preguntas = cargar_preguntas()
    if args.solo:
        preguntas = [p for p in preguntas if p['id'] in args.solo]
    avisos = []
    if not recuperar.qdrant_disponible():
        avisos.append('Qdrant no disponible: respondió la búsqueda híbrida del JSON')
    proveedores = args.proveedores.split(',') if args.proveedores else None
    modo = args.modo or os.environ.get('RAG_MODO') or 'hibrido'
    print(f'{len(preguntas)} preguntas, modo {modo}, pausa {args.pausa:g} s')
    filas = correr(
        preguntas,
        partial(recuperar.recuperar, modo=args.modo),
        partial(responder_como_en_produccion, proveedores=proveedores),
        args.pausa,
    )
    caidas = recuperar.ESTADISTICAS['rerank_no_disponible']
    if caidas:
        avisos.append(f'el reranker no respondió {caidas} veces (se usó la híbrida)')
    anterior = cargar_csv(args.comparar) if args.comparar else None
    base = RESULTADOS / f'{datetime.now():%Y-%m-%d_%H%M}_{modo}'
    guardar_csv(filas, base.with_suffix('.csv'))
    nombre_anterior = args.comparar.name if args.comparar else ''
    texto = reporte(filas, args.nota, anterior, nombre_anterior, avisos)
    base.with_suffix('.md').write_text(texto, encoding='utf-8')
    print()
    print(texto)
    print(f'Tabla: {base.with_suffix(".csv")}')
    print(f'Reporte: {base.with_suffix(".md")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
