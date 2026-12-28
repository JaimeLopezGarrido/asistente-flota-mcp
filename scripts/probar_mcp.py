"""Prueba el cliente MCP sin LLM (L18): lanza los servidores por stdio, arma el menú y llama herramientas.

Uso:
    python -m scripts.probar_mcp
"""

import json
import logging
import sys

from asistente import cliente_mcp

PRUEBAS = [
    ('hora__get_current_time', {'timezone': 'America/Argentina/Buenos_Aires'}),
    ('rentadora__consultar_politica', {'politica_id': 'P6'}),
    ('rentadora__cotizar', {'auto_id': 'A01', 'desde': '2027-01-14', 'hasta': '2027-01-10'}),
    ('hora__get_time_ago', {'days_ago': 1}),
]


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format='%(levelname)s %(name)s: %(message)s')
    menu = cliente_mcp.catalogo()
    print(f'Menú para el modelo: {len(menu)} herramientas por MCP')
    for entrada in menu:
        nombre = entrada['function']['name']
        parametros = ', '.join(entrada['function']['parameters']['properties'])
        print(f'  - {nombre}({parametros})')
    for nombre, argumentos in PRUEBAS:
        resultado = json.dumps(cliente_mcp.llamar(nombre, argumentos), ensure_ascii=False)
        print()
        print(f'{nombre} -> {resultado[:240]}')
    return 0 if menu else 1


if __name__ == '__main__':
    sys.exit(main())
