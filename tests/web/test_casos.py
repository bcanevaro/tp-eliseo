"""Historial de casos (spec panel-web §4.6, VC-070 y VC-071)."""
from __future__ import annotations

import re

from eliseo.plataforma import db, escritura
from eliseo.schemas import Caso, EstadoCaso, ReclamoBorrador


def _sembrar_casos(consorcio_id: str, unidad_id: str, cantidad: int) -> list[int]:
    conn = db.get_conn()
    ids = []
    for i in range(1, cantidad + 1):
        caso = escritura.registrar_caso(
            conn,
            Caso(
                consorcio_id=consorcio_id,
                unidad_id=unidad_id,
                reclamo=ReclamoBorrador(descripcion=f"Reclamo histórico #{i}"),
                estado=EstadoCaso.APROBADO if i % 2 else EstadoCaso.CERRADO,
            ),
        )
        cid = caso.caso_id
        # Fechas crecientes para verificar el orden descendente por actualizado.
        conn.execute(
            "UPDATE casos SET actualizado = ? WHERE caso_id = ?",
            (f"2026-11-{i:02d}T10:00:00", cid),
        )
        ids.append(cid)
    return ids


def test_vc070_historial_muestra_ultimos_20_ordenados_y_enlazados(cliente_admin):
    ids = _sembrar_casos("R4520", "R4520-1A", 25)

    r = cliente_admin.get("/casos")
    assert r.status_code == 200
    assert 'class="p-casos"' in r.text
    assert 'class="c-data-table"' in r.text

    # 20 filas en la tabla, ordenadas de la fecha más reciente (id 25) a la 6.
    enlaces = re.findall(r'class="c-data-table__enlace" href="/casos/(\d+)"', r.text)
    assert len(enlaces) == 20
    esperados = [str(cid) for cid in reversed(ids[-20:])]
    assert enlaces == esperados

    # La etiqueta de unidad viene de padron.unidades ("1°A", no el unidad_id crudo).
    assert re.search(r"<td[^>]*>\s*1°A\s*</td>", r.text)
    assert "R4520-1A" not in r.text
    assert "Aprobado" in r.text
    assert "Cerrado" in r.text


def test_vc071_sin_casos_en_historial_muestra_estado_vacio(cliente_admin):
    r = cliente_admin.get("/casos")
    assert r.status_code == 200
    assert 'class="c-empty-state"' in r.text
    assert 'href="/"' in r.text
    assert 'class="c-data-table"' not in r.text


def test_casos_htmx_devuelve_fragmento(cliente_admin):
    r = cliente_admin.get("/casos", headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert "<html" not in r.text
    assert 'class="p-casos"' in r.text


def test_casos_filtros_por_estado_y_busqueda(cliente_admin):
    ids = _sembrar_casos("R4520", "R4520-1A", 4)
    r_aprob = cliente_admin.get("/casos?estado=APROBADO")
    assert r_aprob.status_code == 200
    enlaces = re.findall(r'class="c-data-table__enlace" href="/casos/(\d+)"', r_aprob.text)
    assert len(enlaces) == 2

    r_q = cliente_admin.get(f"/casos?q=%23{ids[0]}")
    assert r_q.status_code == 200
    enlaces_q = re.findall(r'class="c-data-table__enlace" href="/casos/(\d+)"', r_q.text)
    assert enlaces_q == [str(ids[0])]


def test_navegacion_vecinos_y_documentos_entran_por_edificio(cliente_admin):
    nav = cliente_admin.get("/").text
    assert 'href="/edificios/R4520"' in nav  # la pestaña Edificio abre la ficha del activo
    assert 'href="/vecinos"' not in nav
    assert 'href="/documentos"' not in nav

    rv = cliente_admin.get("/edificios/R4520/vecinos", follow_redirects=False)
    assert rv.status_code == 303 and rv.headers["location"] == "/vecinos"
    rd = cliente_admin.get("/edificios/R4520/documentos", follow_redirects=False)
    assert rd.status_code == 303 and rd.headers["location"] == "/documentos"
