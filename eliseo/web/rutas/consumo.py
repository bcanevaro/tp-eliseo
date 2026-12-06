"""Consumo de IA (spec consumo-llm): cuánto usó Eliseo los modelos de lenguaje en los edificios de
la administración, por día, por componente, por edificio y por modelo.

La ruta solo arma la presentación (textos, formatos, alturas de barras): los totales salen de
`eliseo.panel.consumo.resumen`, que filtra por la administración de la sesión.
"""
from fastapi import APIRouter, Depends, Request

from eliseo.cuentas import Sesion
from eliseo.panel import consumo
from eliseo.web.i18n import _, entero, fecha, ngettext, porcentaje, usd
from eliseo.web.plantillas import render
from eliseo.web.sesion import sesion_actual

router = APIRouter()


def _nombre_componente(clave: str) -> str:
    nombres = {
        "intake": _("Clasificación de mensajes"),
        "documental": _("Búsqueda en reglamento y actas"),
        "redaccion": _("Redacción de respuestas"),
        "gastos": _("Consultas de gastos"),
        "mediador": _("Dictámenes de reclamos"),
        "agrupador": _("Agrupamiento de reportes"),
        "comunicados": _("Redacción de comunicados"),
        "mensajes": _("Redacción de mensajes a vecinos"),
    }
    return nombres.get(clave, clave)


def _llamadas(n: int) -> str:
    return ngettext("%(num)s llamada", "%(num)s llamadas", n, num=entero(n))


def _periodos() -> list[dict]:
    return [
        {"id": "30d", "texto": _("Últimos 30 días"), "href": "/consumo?periodo=30d"},
        {"id": "mes", "texto": _("Este mes"), "href": "/consumo?periodo=mes"},
        {"id": "anterior", "texto": _("Mes anterior"), "href": "/consumo?periodo=anterior"},
    ]


def _metricas(r: consumo.Resumen) -> list[dict]:
    estado = None
    if r.dentro_del_supuesto is True:
        estado = {"texto": _("Dentro del supuesto"), "variante": "ok"}
    elif r.dentro_del_supuesto is False:
        estado = {"texto": _("Por encima del supuesto"), "variante": "pendiente"}
    return [
        {"etiqueta": _("Costo estimado"), "valor": usd(r.costo_usd), "nota": _llamadas(r.llamadas)},
        {"etiqueta": _("Tokens"), "valor": entero(r.tokens),
         "nota": _("%(entrada)s de entrada · %(salida)s de salida",
                   entrada=entero(r.tokens_entrada), salida=entero(r.tokens_salida))},
        {"etiqueta": _("Costo por mensaje"), "valor": usd(r.costo_por_consulta),
         "nota": ngettext("%(num)s mensaje de vecinos", "%(num)s mensajes de vecinos", r.consultas,
                          num=entero(r.consultas))},
        {"etiqueta": _("Costo por reclamo analizado"), "valor": usd(r.costo_por_caso),
         "nota": ngettext("%(num)s reclamo", "%(num)s reclamos", r.casos, num=entero(r.casos))},
        {"etiqueta": _("Costo por unidad funcional, por mes"), "valor": usd(r.costo_uf_mes),
         "nota": _("Supuesto del plan de negocio: %(supuesto)s", supuesto=usd(r.supuesto_uf_mes, decimales=2)),
         "estado": estado},
    ]


def _barras(r: consumo.Resumen) -> tuple[list[dict], str | None]:
    """Una barra por día. Se rotulan el primero, el último y uno cada 7 días (sin pisar al último)."""
    maximo = max((d.costo_usd for d in r.por_dia), default=0)
    n = len(r.por_dia)
    barras = []
    for i, d in enumerate(r.por_dia):
        corto = d.dia.strftime("%d/%m")
        rotular = i == 0 or i == n - 1 or (i % 7 == 0 and n - 1 - i >= 4)
        dato = _("%(dia)s: %(costo)s · %(llamadas)s", dia=corto, costo=usd(d.costo_usd), llamadas=_llamadas(d.llamadas))
        barras.append({
            "altura": round(d.costo_usd / maximo * 100, 1) if maximo else 0,
            "rotulo": corto if rotular else "",
            "dato": dato,
            "accesible": _("%(dia)s: %(costo)s, %(llamadas)s", dia=fecha(d.dia), costo=usd(d.costo_usd),
                           llamadas=_llamadas(d.llamadas)),
            # El dato de las barras del primer y del último tercio se alinea a ese borde (no se sale).
            "lado": "inicio" if i < n / 3 else ("fin" if i >= n * 2 / 3 else ""),
        })
    return barras, (_("Día de mayor costo: %(costo)s", costo=usd(maximo)) if maximo else None)


def _componentes(r: consumo.Resumen) -> list[dict]:
    items = []
    for c in r.por_componente:
        parte = c.costo_usd / r.costo_usd * 100 if r.costo_usd else 0
        items.append({
            "nombre": _nombre_componente(c.clave),
            "valor": usd(c.costo_usd),
            "detalle": _("%(llamadas)s · %(tokens)s tokens", llamadas=_llamadas(c.llamadas),
                         tokens=entero(c.tokens_entrada + c.tokens_salida)),
            "porcentaje": round(parte, 1),
            "porcentaje_texto": porcentaje(parte),
        })
    return items


def _derecha(valor) -> dict:
    return {"valor": valor, "alineacion": "right"}


def _tabla_edificios(r: consumo.Resumen) -> tuple[list[dict], list[dict]]:
    columnas = [{"texto": _("Edificio")}, {"texto": _("Unidades"), "alineacion": "right"},
                {"texto": _("Mensajes"), "alineacion": "right"}, {"texto": _("Reclamos"), "alineacion": "right"},
                {"texto": _("Costo"), "alineacion": "right"}, {"texto": _("Por unidad"), "alineacion": "right"}]
    filas = [{"celdas": [
        ({"tipo": "enlace", "texto": e.nombre, "href": f"/edificios/{e.clave}", "fuerte": True} if e.activo
         else {"valor": _("%(nombre)s (dado de baja)", nombre=e.nombre), "apagado": True}),
        _derecha(entero(e.unidades)), _derecha(entero(e.consultas)), _derecha(entero(e.casos)),
        _derecha(usd(e.costo_usd)), _derecha(usd(e.costo_por_uf)),
    ]} for e in r.por_edificio]
    return columnas, filas


def _tabla_modelos(r: consumo.Resumen) -> tuple[list[dict], list[dict]]:
    columnas = [{"texto": _("Modelo")}, {"texto": _("Llamadas"), "alineacion": "right"},
                {"texto": _("Tokens de entrada"), "alineacion": "right"},
                {"texto": _("Tokens de salida"), "alineacion": "right"},
                {"texto": _("Precio por millón de tokens"), "alineacion": "right"},
                {"texto": _("Costo"), "alineacion": "right"}]
    filas = []
    for m in r.por_modelo:
        if m.precio_entrada is None:
            precio = {"tipo": "badge", "texto": _("Sin precio"), "variante": "pendiente", "alineacion": "right"}
        else:
            precio = _derecha(_("%(entrada)s entrada · %(salida)s salida",
                                entrada=usd(m.precio_entrada, decimales=2), salida=usd(m.precio_salida, decimales=2)))
        filas.append({"celdas": [
            {"valor": m.nombre, "mono": True}, _derecha(entero(m.llamadas)), _derecha(entero(m.tokens_entrada)),
            _derecha(entero(m.tokens_salida)), precio, _derecha(usd(m.costo_usd)),
        ]})
    return columnas, filas


@router.get("/consumo")
def ver(request: Request, periodo: str | None = None, sesion: Sesion = Depends(sesion_actual)):
    """Consumo de IA de la administración en el período elegido (por defecto, los últimos 30 días)."""
    r = consumo.resumen(sesion, periodo)
    barras, maximo = _barras(r)
    col_edificios, filas_edificios = _tabla_edificios(r)
    col_modelos, filas_modelos = _tabla_modelos(r)
    return render(request, "pages/consumo.html", {
        "seccion": "consumo",
        "resumen": r,
        "periodos": _periodos(),
        "periodo": r.periodo.clave,
        "rango": _("Del %(desde)s al %(hasta)s", desde=fecha(r.periodo.desde), hasta=fecha(r.periodo.hasta)),
        "metricas": _metricas(r),
        "barras": barras,
        "maximo": maximo,
        "componentes": _componentes(r),
        "columnas_edificios": col_edificios,
        "filas_edificios": filas_edificios,
        "columnas_modelos": col_modelos,
        "filas_modelos": filas_modelos,
    })
