"""Graba un GIF y una captura del chat real (datos ficticios) para el README.

Con la API corriendo en otra terminal:
    python -m scripts.grabar_demo

Necesita dos librerías que no son dependencias del producto:
    python -m pip install playwright pillow
    python -m playwright install chromium
"""

import argparse
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

IMAGENES = Path(__file__).resolve().parent.parent / 'docs' / 'img'
PREGUNTAS = ('¿Tienen camioneta del 10 al 14 de marzo?', '¿Qué hago si pincho una goma?')
# Solo las respuestas del modelo tienen la línea de detalle; el saludo inicial no
RESPUESTAS = '.msj.bot .detalle'
ESPERA_MAXIMA_MS = 60_000


def foto(pagina: Page) -> Image.Image:
    """Captura lo que se ve ahora en la ventana."""
    return Image.open(io.BytesIO(pagina.screenshot())).convert('RGB')


def grabar(pagina: Page) -> tuple[list[Image.Image], list[int]]:
    """Conversa con el asistente. Devuelve los cuadros y cuántos milisegundos dura cada uno."""
    cuadros = [foto(pagina)]
    duraciones = [1500]
    for numero, pregunta in enumerate(PREGUNTAS):
        pagina.fill('#texto', pregunta)
        cuadros.append(foto(pagina))
        duraciones.append(1200)
        pagina.click('#enviar')
        pagina.wait_for_timeout(400)
        cuadros.append(foto(pagina))
        duraciones.append(900)
        pagina.locator(RESPUESTAS).nth(numero).wait_for(timeout=ESPERA_MAXIMA_MS)
        pagina.wait_for_timeout(400)
        cuadros.append(foto(pagina))
        duraciones.append(5000)
    return cuadros, duraciones


def main() -> int:
    parser = argparse.ArgumentParser(description='Grabar el GIF de la demo')
    parser.add_argument('--url', default='http://127.0.0.1:8000/')
    args = parser.parse_args()
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page(viewport={'width': 440, 'height': 760}, device_scale_factor=2)
        pagina.goto(args.url)
        cuadros, duraciones = grabar(pagina)
        navegador.close()
    IMAGENES.mkdir(parents=True, exist_ok=True)
    gif = IMAGENES / 'demo.gif'
    cuadros[0].save(gif, save_all=True, append_images=cuadros[1:], duration=duraciones, loop=0, optimize=True)
    cuadros[-1].save(IMAGENES / 'demo.png')
    print(f'Listo: {gif.name} ({gif.stat().st_size / 1024:.0f} KB) y demo.png en docs/img')
    return 0


if __name__ == '__main__':
    sys.exit(main())
