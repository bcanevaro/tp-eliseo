"""Documentos del edificio (spec panel-web §4.10): VC-095 a VC-103, aislamiento y CSRF.

El índice de Pinecone se simula igual que en `tests/test_documentos.py`: monkeypatch sobre
`eliseo.vectores.hay_pinecone` y `eliseo.vectores.get_index` devolviendo `IndiceFalso({})`.
"""
import json
import re

import pytest

from eliseo import documentos as docs, vectores
from eliseo.panel import documentos as panel_docs
from eliseo.plataforma.db import get_conn
from tests.cuentas_demo import sesion_demo
from tests.test_documentos import ACTA, REGLAMENTO
from tests.test_padron import IndiceFalso

HX = {"HX-Request": "true"}


def _simular_pinecone(monkeypatch, indice=None):
    """Simula Pinecone disponible (con `IndiceFalso`) o caído/ausente si `indice is False`."""
    if indice is False:
        monkeypatch.setattr(vectores, "hay_pinecone", lambda: False)
        return None
    falso = indice if indice is not None else IndiceFalso({})
    monkeypatch.setattr(vectores, "hay_pinecone", lambda: True)
    monkeypatch.setattr(vectores, "get_index", lambda crear=False: falso)
    return falso


def _activar(cliente, post_csrf, consorcio_id: str) -> None:
    r = post_csrf(cliente, "/edificio-activo", {"consorcio_id": consorcio_id, "origen": "/documentos"},
                  follow_redirects=False)
    assert r.status_code == 303


def _extraer_revision_id(html: str) -> str:
    m = re.search(r'name="revision_id"\s+value="([^"]+)"', html)
    assert m, "No se encontró el campo oculto revision_id en la vista previa"
    return m.group(1)


# ------------------------------------------------------------------ VC-095

def test_vc095_lista_con_reglamento_vigente_y_acta_de_baja(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    indice = _simular_pinecone(monkeypatch)
    cid = edificios_extra["CORRIENTES"]
    ses = sesion_demo()
    panel_docs.confirmar(ses, cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg-corrientes.md", index=indice)
    acta_id = panel_docs.confirmar(ses, cid, "Acta", ACTA.encode("utf-8"), "acta-2024.md", index=indice)
    panel_docs.dar_de_baja(ses, cid, acta_id, index=indice)

    _activar(cliente_admin, post_csrf, cid)
    r = cliente_admin.get("/documentos")
    assert r.status_code == 200
    html = r.text
    # 2 filas en la tabla de documentos
    assert html.count('<tr class="c-data-table__fila">') == 2
    assert "Reglamento" in html and "REGLAMENTO" in html and "01/03/2001" in html
    assert "Vigente" in html and "Indexado" in html
    assert "Acta" in html and "ACTA-2024-05-10" in html and "10/05/2024" in html
    assert "De baja" in html
    assert ses.email in html


# ------------------------------------------------------------------ VC-096

def test_vc096_aviso_sin_reglamento_activo(edificios_extra, cliente_admin, post_csrf):
    aviso = "Este edificio no tiene reglamento: el bot no puede responder consultas de reglamento."
    cid_sin = edificios_extra["CORRIENTES"]
    _activar(cliente_admin, post_csrf, cid_sin)
    assert aviso in cliente_admin.get("/documentos").text

    _activar(cliente_admin, post_csrf, "R4520")
    assert aviso not in cliente_admin.get("/documentos").text


# ------------------------------------------------------------------ VC-097

def test_vc097_reintentar_indexacion_informa_resultado(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    cid = edificios_extra["CORRIENTES"]
    ses = sesion_demo()
    # Guardado sin Pinecone: queda activo pero con indexado = 0.
    _simular_pinecone(monkeypatch, False)
    panel_docs.confirmar(ses, cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md")

    _activar(cliente_admin, post_csrf, cid)
    html = cliente_admin.get("/documentos").text
    assert "pendientes de indexar" in html
    assert "Reintentar indexación" in html

    # Si sigue sin Pinecone, informa que no se pudo indexar.
    r_falla = post_csrf(cliente_admin, "/documentos/reintentar", headers=HX)
    assert r_falla.status_code == 200
    assert json.loads(r_falla.headers["HX-Trigger"]) == {
        "toast": {"mensaje": "No se pudo indexar: probá más tarde."},
    }

    # Con Pinecone funcionando, indexa y desaparece el aviso.
    indice = _simular_pinecone(monkeypatch)
    r_ok = post_csrf(cliente_admin, "/documentos/reintentar", headers=HX)
    assert r_ok.status_code == 200
    assert json.loads(r_ok.headers["HX-Trigger"]) == {"toast": {"mensaje": "Documentos indexados."}}
    assert "Reintentar indexación" not in r_ok.text
    assert panel_docs.listar(ses, cid)[0]["indexado"] == 1
    assert f"{cid}:REG-18" in indice.ids["documentos"]


# ------------------------------------------------------------------ VC-098

def test_vc098_descarga_original_con_nombre_guardado(edificios_extra, cliente_admin, monkeypatch):
    _simular_pinecone(monkeypatch, False)
    cid = edificios_extra["CORRIENTES"]
    ses = sesion_demo()
    panel_docs.confirmar(ses, cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md")
    contenido_crlf = ACTA.replace("\n", "\r\n").encode("utf-8")
    acta_id = panel_docs.confirmar(ses, cid, "Acta", contenido_crlf, "asamblea-mayo-2024.md")

    r = cliente_admin.get(f"/documentos/{acta_id}/original")
    assert r.status_code == 200
    assert r.content == contenido_crlf
    assert 'filename="asamblea-mayo-2024.md"' in r.headers["content-disposition"]

    # BR-003: igual con HX-Request.
    r_hx = cliente_admin.get(f"/documentos/{acta_id}/original", headers=HX)
    assert r_hx.status_code == 200
    assert r_hx.content == contenido_crlf
    assert r_hx.headers["content-disposition"] == r.headers["content-disposition"]


# ------------------------------------------------------------------ VC-099

def test_vc099_baja_de_acta_y_reglamento_sin_esa_accion(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    indice = _simular_pinecone(monkeypatch)
    cid = edificios_extra["CORRIENTES"]
    ses = sesion_demo()
    reg_id = panel_docs.confirmar(ses, cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md", index=indice)
    acta_id = panel_docs.confirmar(ses, cid, "Acta", ACTA.encode("utf-8"), "acta.md", index=indice)

    _activar(cliente_admin, post_csrf, cid)
    html = cliente_admin.get("/documentos").text
    assert f'data-abre-dialogo="dialogo-baja-doc-{acta_id}"' in html
    assert f'dialogo-baja-doc-{reg_id}' not in html
    assert f'/documentos/{reg_id}/baja' not in html

    # Un POST directo al reglamento no lo da de baja (422).
    r_reg = post_csrf(cliente_admin, f"/documentos/{reg_id}/baja", headers=HX)
    assert r_reg.status_code == 422
    assert get_conn().execute("SELECT estado FROM documentos WHERE doc_id = ?", (reg_id,)).fetchone()["estado"] == "activo"

    # Confirmar la baja del acta la pasa a estado 'baja' y la fila dice "De baja".
    r_baja = post_csrf(cliente_admin, f"/documentos/{acta_id}/baja", headers=HX)
    assert r_baja.status_code == 200
    assert get_conn().execute("SELECT estado FROM documentos WHERE doc_id = ?", (acta_id,)).fetchone()["estado"] == "baja"
    assert "De baja" in r_baja.text
    assert f'data-abre-dialogo="dialogo-baja-doc-{acta_id}"' not in r_baja.text
    assert json.loads(r_baja.headers["HX-Trigger"]) == {"toast": {"mensaje": "ACTA-2024-05-10 dado de baja."}}


# ------------------------------------------------------------------ VC-100

def test_vc100_plantilla_segun_tipo_elegido(cliente_admin):
    html_acta = cliente_admin.get("/documentos?tipo=Acta").text
    assert 'href="/documentos/plantilla/acta"' in html_acta
    assert "Descargar plantilla de acta" in html_acta

    r_acta = cliente_admin.get("/documentos/plantilla/acta")
    assert r_acta.status_code == 200
    assert r_acta.text == docs.PLANTILLA["Acta"]
    assert 'filename="plantilla-acta.md"' in r_acta.headers["content-disposition"]

    r_reg = cliente_admin.get("/documentos/plantilla/reglamento")
    assert r_reg.status_code == 200
    assert r_reg.text == docs.PLANTILLA["Reglamento"]

    r_otro = cliente_admin.get("/documentos/plantilla/otro")
    assert r_otro.status_code == 200 and r_otro.text == docs.PLANTILLA["Otro"]
    assert cliente_admin.get("/documentos/plantilla/inexistente").status_code == 404


# ------------------------------------------------------------------ VC-101

def test_vc101_acta_con_id_repetido_lista_error_con_linea_y_sin_confirmar(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    _simular_pinecone(monkeypatch, False)
    cid = edificios_extra["CORRIENTES"]
    panel_docs.confirmar(sesion_demo(), cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md")
    _activar(cliente_admin, post_csrf, cid)

    acta_repetida = ACTA.replace("## ACTA-2024-05-10#2", "## ACTA-2024-05-10#1")
    r = post_csrf(
        cliente_admin,
        "/documentos/revisar",
        {"tipo": "Acta"},
        files={"archivo": ("acta-mala.md", acta_repetida.encode("utf-8"), "text/markdown")},
        headers=HX,
    )
    assert r.status_code == 422
    assert "Línea 8:" in r.text
    assert "repetido" in r.text
    assert 'action="/documentos/confirmar"' not in r.text
    assert ">Confirmar<" not in r.text

    # Un PDF dañado también da 422 sin Confirmar (uno con texto se convierte: test_vc101b).
    r_pdf = post_csrf(
        cliente_admin,
        "/documentos/revisar",
        {"tipo": "Reglamento"},
        files={"archivo": ("reg.pdf", b"%PDF-1.7 binario", "application/pdf")},
        headers=HX,
    )
    assert r_pdf.status_code == 422
    assert "dañado" in r_pdf.text
    assert ">Confirmar<" not in r_pdf.text


def test_vc101b_reglamento_en_pdf_se_convierte_y_se_guarda_con_su_original(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    from tests.pdf_simple import pdf_con_texto

    _simular_pinecone(monkeypatch, False)
    cid = edificios_extra["CORRIENTES"]
    _activar(cliente_admin, post_csrf, cid)
    contenido = pdf_con_texto([["Reglamento de copropiedad", "ARTÍCULO 1°: OBJETO. Regula el uso del edificio.",
                                "ARTÍCULO 2°: Mascotas. Se permiten animales domésticos."]])
    sin_fecha = post_csrf(cliente_admin, "/documentos/revisar", {"tipo": "Reglamento"},
                          files={"archivo": ("reglamento.pdf", contenido, "application/pdf")}, headers=HX)
    assert sin_fecha.status_code == 422 and "Falta la fecha del documento" in sin_fecha.text
    r = post_csrf(cliente_admin, "/documentos/revisar", {"tipo": "Reglamento", "fecha": "1998-06-15"},
                  files={"archivo": ("reglamento.pdf", contenido, "application/pdf")}, headers=HX)
    assert r.status_code == 200, r.text
    assert "2 artículos" in r.text and "REG-2" in r.text and "Mascotas" in r.text and "15/06/1998" in r.text
    rid = re.search(r'name="revision_id" value="([^"]+)"', r.text).group(1)
    r = post_csrf(cliente_admin, "/documentos/confirmar", {"revision_id": rid}, headers=HX)
    assert r.status_code == 200 and "REGLAMENTO guardado" in r.headers.get("HX-Trigger", "")
    doc = next(d for d in panel_docs.listar(sesion_demo(), cid) if d["estado"] == "activo")
    original = cliente_admin.get(f"/documentos/{doc['doc_id']}/original")
    assert original.headers["content-type"] == "application/pdf" and original.content == contenido


# ------------------------------------------------------------------ VC-102

def test_vc102_revision_de_reglamento_valido_con_uno_vigente(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    _simular_pinecone(monkeypatch, False)
    cid = edificios_extra["CORRIENTES"]
    panel_docs.confirmar(sesion_demo(), cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md")
    _activar(cliente_admin, post_csrf, cid)

    nuevo = REGLAMENTO.replace("Se permiten animales domésticos", "Se permiten solo perros y gatos")
    r = post_csrf(
        cliente_admin,
        "/documentos/revisar",
        {"tipo": "Reglamento"},
        files={"archivo": ("reg-nuevo.md", nuevo.encode("utf-8"), "text/markdown")},
        headers=HX,
    )
    assert r.status_code == 200
    html = r.text
    assert "REGLAMENTO" in html
    assert "01/03/2001" in html
    assert "3 artículos" in html
    assert "REG-1" in html and "REG-14" in html and "REG-18" in html
    assert "Se permiten solo perros y gatos" in html
    assert "Este reglamento va a reemplazar al vigente." in html
    assert 'action="/documentos/confirmar"' in html


# ------------------------------------------------------------------ VC-103

def test_vc103_confirmar_guarda_y_cancelar_no_cambia_la_base(
    edificios_extra, cliente_admin, post_csrf, monkeypatch,
):
    indice = _simular_pinecone(monkeypatch)
    cid = edificios_extra["CORRIENTES"]
    ses = sesion_demo()
    panel_docs.confirmar(ses, cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md", index=indice)
    _activar(cliente_admin, post_csrf, cid)

    # 1) Revisar un acta y Cancelar → la base no cambia y el formulario queda vacío.
    r_rev = post_csrf(
        cliente_admin,
        "/documentos/revisar",
        {"tipo": "Acta"},
        files={"archivo": ("acta-2024.md", ACTA.encode("utf-8"), "text/markdown")},
        headers=HX,
    )
    assert r_rev.status_code == 200
    assert "ACTA-2024-05-10" in r_rev.text
    assert "REG-14 (reemplaza)" in r_rev.text
    assert len(panel_docs.listar(ses, cid)) == 1

    r_cancel = cliente_admin.get("/documentos", headers=HX)
    assert r_cancel.status_code == 200
    assert 'action="/documentos/revisar"' in r_cancel.text
    assert 'action="/documentos/confirmar"' not in r_cancel.text
    assert len(panel_docs.listar(ses, cid)) == 1

    # 2) Confirmar el acta → queda activa en la base y aparece el mensaje de FR-103.
    rid = _extraer_revision_id(r_rev.text)
    r_conf = post_csrf(cliente_admin, "/documentos/confirmar", {"revision_id": rid}, headers=HX)
    assert r_conf.status_code == 200
    assert json.loads(r_conf.headers["HX-Trigger"]) == {
        "toast": {"mensaje": "ACTA-2024-05-10 guardado: el bot ya lo usa."},
    }
    docs_actuales = panel_docs.listar(ses, cid)
    assert any(d["ref"] == "ACTA-2024-05-10" and d["estado"] == "activo" and d["indexado"] == 1 for d in docs_actuales)
    assert "ACTA-2024-05-10" in r_conf.text
    assert 'action="/documentos/revisar"' in r_conf.text

    # Reutilizar un revision_id ya confirmado da 422.
    r_dup = post_csrf(cliente_admin, "/documentos/confirmar", {"revision_id": rid}, headers=HX)
    assert r_dup.status_code == 422


# ------------------------------------------------------------------ Aislamiento y CSRF

def test_aislamiento_y_csrf_en_documentos(
    edificios_extra, cliente_admin, fabrica_clientes, ingresar, post_csrf, monkeypatch,
):
    _simular_pinecone(monkeypatch, False)
    ses = sesion_demo()
    cid = edificios_extra["CORRIENTES"]
    panel_docs.confirmar(ses, cid, "Reglamento", REGLAMENTO.encode("utf-8"), "reg.md")
    acta_id = panel_docs.confirmar(ses, cid, "Acta", ACTA.encode("utf-8"), "acta.md")

    # Otra administración no puede descargar ni dar de baja documentos ajenos (BR-002 / FR-010).
    otra = fabrica_clientes()
    ingresar(otra, *edificios_extra["CUENTA_PEREYRA"])
    assert otra.get(f"/documentos/{acta_id}/original").status_code == 404
    assert post_csrf(otra, f"/documentos/{acta_id}/baja").status_code == 404

    # Sin token CSRF → 403 en todos los POST de documentos (BR-004).
    assert cliente_admin.post("/documentos/reintentar").status_code == 403
    assert cliente_admin.post(f"/documentos/{acta_id}/baja").status_code == 403
    assert cliente_admin.post("/documentos/confirmar", data={"revision_id": "x"}).status_code == 403
    assert cliente_admin.post(
        "/documentos/revisar",
        data={"tipo": "Reglamento"},
        files={"archivo": ("r.md", REGLAMENTO.encode("utf-8"), "text/markdown")},
    ).status_code == 403
    assert get_conn().execute("SELECT estado FROM documentos WHERE doc_id = ?", (acta_id,)).fetchone()["estado"] == "activo"
