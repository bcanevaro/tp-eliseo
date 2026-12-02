"""Presentación del corte del edificio (spec panel-web §4.3): agrupa las unidades por piso y depto.

Es una conversión de presentación (BR-001, excepción): no consulta nada, recibe lo que devuelve
`padron.unidades`. La iteración 4 la extiende con el estado de cada celda para la bandeja.
"""
from __future__ import annotations


def grilla(unidades: list[dict]) -> dict:
    """Las unidades como grilla del corte (FR-030): `deptos` en orden alfabético y `filas` de mayor a
    menor piso, cada una `{"piso": int, "celdas": [unidad | None, ...]}` con una celda por depto
    (None si en ese piso falta ese depto: un hueco). Cada unidad es el dict de `padron.unidades`."""
    deptos = sorted({str(u["depto"]) for u in unidades})
    por_posicion = {(int(u["piso"]), str(u["depto"])): u for u in unidades}
    pisos = sorted({int(u["piso"]) for u in unidades}, reverse=True)
    return {
        "deptos": deptos,
        "filas": [{"piso": p, "celdas": [por_posicion.get((p, d)) for d in deptos]} for p in pisos],
    }
