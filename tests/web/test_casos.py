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
