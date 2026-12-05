"""Spec panel-admin (deltas de agrupar-problematicas): grupos en la bandeja y en el caso, Separar
con confirmación y Agrupar con… desde la web (`POST /grupos/separar` y `POST /grupos/agrupar`)."""
from eliseo.plataforma import escritura, grupos
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Caso, EstadoCaso, ReclamoBorrador
from tests.web.conftest import detalle, filas


def _urgencia_agrupada(demo) -> int:
    """Una segunda urgencia (5°B) agrupada por la IA con la de la demo (2°A). Devuelve su id."""
    conn = get_conn()
    g = grupos.crear(conn, "R4520", "urgencia", "olor a gas")
    grupos.sumar(conn, g, "derivacion", demo["URGENCIA_ID"], telefono=demo["VECINOS"]["R4520-2A"]["telefono"],
                 por="inicio")
    otra = escritura.crear_derivacion(conn, "urgencia", "Huele a gas en la escalera", consorcio_id="R4520",
                                      unidad_id="R4520-5B", telefono=demo["VECINOS"]["R4520-5B"]["telefono"])
    grupos.sumar(conn, g, "derivacion", otra, telefono=demo["VECINOS"]["R4520-5B"]["telefono"], por="agrupador",
                 confianza=0.92, motivo="El mismo olor a gas en los espacios comunes.")
    return otra


def test_bandeja_muestra_una_fila_por_grupo(cliente_admin, bandeja_demo):
    otra = _urgencia_agrupada(bandeja_demo)
    html = cliente_admin.get("/").text
    assert bandeja_demo["URGENCIA"] in filas(html) and f"derivacion-{otra}" not in filas(html)
    assert "2 vecinos · 2°A, 5°B" in html


def test_detalle_del_grupo_marca_lo_que_hizo_la_ia(cliente_admin, bandeja_demo):
    otra = _urgencia_agrupada(bandeja_demo)
    html = detalle(cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text)
    assert "Lo reportaron 2 vecinos" in html
    assert "Agrupado por la IA · 92% de confianza" in html and "El mismo olor a gas" in html
    assert f'data-abre-dialogo="dialogo-separar-derivacion-{otra}"' in html
    assert '<dialog class="c-confirm-dialog" id="dialogo-separar-derivacion-' in html
    assert "Respuesta a los 2 vecinos" in html


def test_separar_desde_la_web(cliente_admin, bandeja_demo, post_csrf):
    otra = _urgencia_agrupada(bandeja_demo)
    r = post_csrf(cliente_admin, "/grupos/separar", {"ref": f"derivacion-{otra}", "volver": "/"},
                  follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert f"derivacion-{otra}" in filas(cliente_admin.get("/").text)


def test_volver_solo_a_rutas_locales(cliente_admin, bandeja_demo, post_csrf):
    otra = _urgencia_agrupada(bandeja_demo)
    r = post_csrf(cliente_admin, "/grupos/separar", {"ref": f"derivacion-{otra}", "volver": "//malo.com"},
                  follow_redirects=False)
    assert r.headers["location"] == "/"


def test_agrupar_dos_casos_desde_la_pagina_del_caso(cliente_admin, bandeja_demo, post_csrf):
    conn = get_conn()
    otro = escritura.registrar_caso(conn, Caso(
        consorcio_id="R4520", unidad_id="R4520-5B", estado=EstadoCaso.PENDIENTE_APROBACION,
        reclamo=ReclamoBorrador(descripcion="Humedad en el techo del pasillo", ambiente="pasillo"))).caso_id
    principal = bandeja_demo["PENDIENTE_ID"]
    html = cliente_admin.get(f"/casos/{principal}").text
    assert 'action="/grupos/agrupar"' in html and f'value="caso-{otro}"' in html
    r = post_csrf(cliente_admin, "/grupos/agrupar",
                  {"ref": f"caso-{principal}", "con": f"caso-{otro}", "volver": f"/casos/{principal}"},
                  follow_redirects=False)
    assert r.status_code == 303
    assert escritura.obtener_caso(conn, otro).estado is EstadoCaso.AGRUPADO
    html = cliente_admin.get(f"/casos/{principal}").text
    assert "Lo reportaron 2 vecinos" in html and "Los reportes quedaron agrupados." in html


def test_agrupar_tipos_distintos_avisa_y_no_cambia_nada(cliente_admin, bandeja_demo, post_csrf):
    r = post_csrf(cliente_admin, "/grupos/agrupar",
                  {"ref": bandeja_demo["URGENCIA"], "con": bandeja_demo["SIN_FUENTE"], "volver": "/"},
                  follow_redirects=True)
    assert "Solo se agrupan reportes del mismo tipo" in r.text
    assert get_conn().execute("SELECT COUNT(*) FROM grupos").fetchone()[0] == 0
