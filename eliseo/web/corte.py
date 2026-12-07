"""Presentación del corte del edificio (spec panel-web §4.3): agrupa las unidades por piso y depto,
y las enriquece con el estado de la bandeja, los vecinos de cada unidad y la unidad de arriba.

Es una conversión de presentación (BR-001, excepción): no consulta nada, recibe lo que devuelven
`padron.unidades`, `servicio.vecinos` y `servicio.bandeja`.
"""
from __future__ import annotations

from eliseo.panel import servicio
from eliseo.web import bandeja
from eliseo.web.i18n import _

MAX_NOMBRES = 2  # vecinos que entran en la celda; el resto va como "y N más"


def nombres_en_celda(nombres: list[str]) -> list[str]:
    """Las líneas de la celda de una unidad sin pendientes: un vecino por línea y, si son más de
    MAX_NOMBRES, "y N más" en la última."""
    if len(nombres) <= MAX_NOMBRES:
        return list(nombres)
    return [*nombres[:MAX_NOMBRES], _("y %(num)s más", num=len(nombres) - MAX_NOMBRES)]


def unir_nombres(nombres: list[str]) -> str:
    """"Ana", "Ana y Luis", "Ana, Luis y Sol" (para el aria-label)."""
    if len(nombres) <= 1:
        return "".join(nombres)
    return _("%(primeros)s y %(ultimo)s", primeros=", ".join(nombres[:-1]), ultimo=nombres[-1])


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


def etiqueta_piso(piso: int) -> str:
    """Etiqueta visible de una fila del corte (FR-031): "PB" para piso 0, "<n>°" para el resto."""
    return _("PB") if piso == 0 else f"{piso}°"


def leyenda() -> list[dict]:
    """Los 5 estados del corte en el orden de prioridad de FR-021 (FR-037)."""
    etiquetas = {
        "urgencias": _("Urgencia"),
        "pendientes": _("Por aprobar"),
        "sin_fuente": _("Consulta sin fuente"),
        "hablar": _("Pide una persona"),
        "incompletos": _("Incompleto"),
    }
    return [{"estado": bandeja.ESTADOS[g], "etiqueta": etiquetas[g]} for g in bandeja.grupos_en_orden()]


def _unidad_arriba(unidades: list[dict], elegido: tuple[str, servicio.Item] | None) -> str | None:
    """FR-036: si hay un caso seleccionado, el `unidad_id` del piso inmediato superior con el mismo
    depto, o None si no existe."""
    if not elegido or elegido[1].tipo != "caso" or not elegido[1].unidad_id:
        return None
    por_id = {u["unidad_id"]: u for u in unidades}
    actual = por_id.get(elegido[1].unidad_id)
    if not actual:
        return None
    por_posicion = {(int(u["piso"]), str(u["depto"])): u["unidad_id"] for u in unidades}
    return por_posicion.get((int(actual["piso"]) + 1, str(actual["depto"])))


def grilla_columna(unidades: list[dict], unidad_id: str) -> dict | None:
    """FR-055: corte reducido de la columna de `unidad_id` (mismo depto, hasta 2 pisos arriba y 1
    abajo, si existen), armado reusando `grilla(unidades)` para `building_elevation(..., "compact")`.

    Devuelve None si `unidad_id` no está en `unidades`; si está, devuelve el dict de `grilla(...)`
    enriquecido con `con_etiquetas=True`, `depto`, `arriba` (dict de la unidad de arriba o None)
    y cada celda con `selected` y `arriba`."""
    actual = next((u for u in unidades if u["unidad_id"] == unidad_id), None)
    if actual is None:
        return None
    piso = int(actual["piso"])
    depto = str(actual["depto"])
    columna = [u for u in unidades if str(u["depto"]) == depto and piso - 1 <= int(u["piso"]) <= piso + 2]
    base = grilla(columna)
    arriba_unidad = next((u for u in columna if int(u["piso"]) == piso + 1), None)
    filas = []
    for fila in base["filas"]:
        celdas = []
        for u in fila["celdas"]:
            if u is None:
                celdas.append(None)
                continue
            celdas.append({
                **u,
                "selected": u["unidad_id"] == unidad_id,
                "arriba": int(u["piso"]) == piso + 1,
            })
        filas.append({"piso": fila["piso"], "etiqueta": etiqueta_piso(fila["piso"]), "celdas": celdas})
    return {
        "deptos": base["deptos"],
        "filas": filas,
        "con_etiquetas": True,
        "depto": depto,
        "actual": actual,
        "arriba": arriba_unidad,
    }


def grilla_bandeja(
    unidades: list[dict],
    vecinos: list[dict],
    grupos: dict[str, list[servicio.Item]],
    *,
    grupo_activo: str | None = None,
    elegido: tuple[str, servicio.Item] | None = None,
    unidad_elegida: str | None = None,
) -> dict:
    """Enriquece `grilla(unidades)` para la variante completa de `building_elevation` en la bandeja.

    Conserva `deptos` y `filas` (`piso`, `etiqueta`, `celdas`) y agrega `tiene_pb` (True si hay
    unidades en piso 0, FR-031). Cada celda no nula es el dict de la unidad más `etiqueta`,
    `subtitulo`, `estado`, `cantidad`, `selected`, `arriba`, `sel`, `href`, `aria_label` y `attrs`.
    El `subtitulo` de una unidad sin pendientes es la lista de sus vecinos (uno por línea).
    """
    base = grilla(unidades)
    vecinos_por_unidad: dict[str, list[str]] = {}
    for v in vecinos:
        vecinos_por_unidad.setdefault(v["unidad_id"], []).append(v["nombre"])

    items_por_unidad: dict[str, list[tuple[str, servicio.Item]]] = {}
    for g in bandeja.grupos_en_orden():
        for item in grupos.get(g, []):
            if item.unidad_id:
                items_por_unidad.setdefault(item.unidad_id, []).append((g, item))

    unidad_seleccionada = unidad_elegida or (elegido[1].unidad_id if elegido else None)
    arriba_id = _unidad_arriba(unidades, elegido)
    etiquetas_estado = bandeja.etiquetas_elemento()

    filas = []
    for fila in base["filas"]:
        celdas = []
        for u in fila["celdas"]:
            if u is None:
                celdas.append(None)
                continue
            uid = u["unidad_id"]
            unidad_lab = u["unidad"]
            items = items_por_unidad.get(uid, [])
            cantidad = len(items)
            selected = uid == unidad_seleccionada
            arriba = (uid == arriba_id) and not selected
            if items:
                top_grupo, top_item = items[0]
                estado = bandeja.ESTADOS[top_grupo]
                texto_estado = etiquetas_estado[top_grupo]
                sel_celda = bandeja.clave(top_item)
                subtitulo = _("Unidad de arriba") if arriba else texto_estado
                if arriba:
                    aria_label = _("%(unidad)s, %(estado)s, Unidad de arriba",
                                   unidad=unidad_lab, estado=texto_estado)
                elif cantidad > 1:
                    aria_label = _("%(unidad)s, %(estado)s (%(cantidad)s)",
                                   unidad=unidad_lab, estado=texto_estado, cantidad=cantidad)
                else:
                    aria_label = _("%(unidad)s, %(estado)s", unidad=unidad_lab, estado=texto_estado)
            else:
                estado = "vacia"
                sel_celda = bandeja.clave_unidad(uid)
                nombres = vecinos_por_unidad.get(uid, [])
                subtitulo = _("Unidad de arriba") if arriba else (nombres_en_celda(nombres) or None)
                if arriba:
                    aria_label = _("%(unidad)s, Unidad de arriba", unidad=unidad_lab)
                elif nombres:
                    aria_label = _("%(unidad)s, sin pendientes, %(vecino)s",
                                   unidad=unidad_lab, vecino=unir_nombres(nombres))
                else:
                    aria_label = _("%(unidad)s, sin pendientes", unidad=unidad_lab)
            href = bandeja.url(grupo_activo, sel_celda)
            attrs = {
                "hx-get": bandeja.url(grupo_activo, sel_celda, "/bandeja/detalle"),
                "hx-target": "#bandeja-detalle",
                "hx-swap": "outerHTML",
                "hx-push-url": href,
            }
            celdas.append({
                **u,
                "etiqueta": unidad_lab,
                "subtitulo": subtitulo,
                "estado": estado,
                "cantidad": cantidad,
                "selected": selected,
                "arriba": arriba,
                "sel": sel_celda,
                "href": href,
                "aria_label": aria_label,
                "attrs": attrs,
            })
        filas.append({"piso": fila["piso"], "etiqueta": etiqueta_piso(fila["piso"]), "celdas": celdas})

    return {
        "deptos": base["deptos"],
        "filas": filas,
        "tiene_pb": any(f["piso"] == 0 for f in base["filas"]),
    }
