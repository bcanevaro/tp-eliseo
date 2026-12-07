"""Decisión del caso con confirmación: VC-056 a VC-063, VC-117 y VC-118 (vista previa)."""
import json
import re

from eliseo import ejecucion
from eliseo.panel import servicio
from eliseo.plataforma.db import get_conn
from eliseo.schemas import EstadoCaso
from tests.cuentas_demo import sesion_demo

HX = {"HX-Request": "true"}


def test_vc056_y_vc057_panel_decision_con_aprobar_y_mensaje_propuesto(cliente_admin, caso_esperando_decision):
    """VC-056: panel con Aprobar, Modificar y Rechazar, Aprobar elegido.
    VC-057: campo 'Mensaje al vecino' de Modificar trae el mensaje propuesto por la IA."""
    det = servicio.detalle_caso(sesion_demo(), caso_esperando_decision)
    html = cliente_admin.get(f"/casos/{caso_esperando_decision}").text

    assert "Tu decisión" in html
    assert "Quién decide" not in html
    assert "Aprobar" in html and "Modificar" in html and "Rechazar" in html
    assert re.search(r'<input class="c-segmented__input"[^>]*value="APROBAR"[^>]*checked', html)
    assert not re.search(r'<input class="c-segmented__input"[^>]*value="MODIFICAR"[^>]*checked', html)
    assert not re.search(r'<input class="c-segmented__input"[^>]*value="RECHAZAR"[^>]*checked', html)

    # VC-057: textarea de Modificar precargado con el mensaje propuesto.
    assert "Mensaje al vecino" in html
    m = re.search(r'<textarea[^>]*name="mensaje_modificar"[^>]*>(.*?)</textarea>', html, re.S)
    assert m and m.group(1) == det.dictamen.mensaje_vecino

    # Campos de Rechazar presentes con atributos para deshabilitar el envío sin motivo.
    assert "Motivo del rechazo (obligatorio)" in html
    assert "Tu respuesta al vecino (opcional)" in html
    assert "data-motivo-rechazo" in html
    assert "data-decision-submit" in html


def test_vc058_y_vc118_rechazar_sin_motivo_y_modificar_vacio_devuelven_422(
    cliente_admin, caso_esperando_decision, post_csrf,
):
    """VC-058 y VC-118: POST /vista-previa con motivo vacío → 422 con error junto al campo, sin
    diálogo, botón deshabilitado y conservación de lo escrito."""
    r = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "RECHAZAR", "motivo": "   ", "mensaje_rechazar": "Te avisamos mañana."},
        headers=HX,
    )
    assert r.status_code == 422
    assert r.headers["HX-Retarget"] == "#caso-decision"
    assert r.headers["HX-Reswap"] == "outerHTML"
    assert "<dialog" not in r.text
    assert "rechazar exige un motivo" in r.text
    assert 'class="c-field__error"' in r.text
    assert "Te avisamos mañana." in r.text
    assert re.search(r'<button[^>]*disabled[^>]*data-decision-submit', r.text)

    # También 422 al modificar con mensaje vacío (BR-032 / FR-118).
    r_mod = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "MODIFICAR", "mensaje_modificar": "   "},
        headers=HX,
    )
    assert r_mod.status_code == 422
    assert "<dialog" not in r_mod.text
    assert "modificar exige el mensaje final editado" in r_mod.text


def test_vc059_vista_previa_aprobar_modificar_y_rechazar(cliente_admin, caso_esperando_decision, post_csrf):
    """VC-059: Aprobar muestra destinatario, mensaje igual a ejecucion.mensaje_aprobado y pedido;
    Rechazar sin respuesta muestra 'No se le envía ningún mensaje al vecino.' y el motivo."""
    det = servicio.detalle_caso(sesion_demo(), caso_esperando_decision)
    esperado_aprobar = ejecucion.mensaje_aprobado(det.caso, det.dictamen, None)

    r_ap = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "APROBAR"},
        headers=HX,
    )
    assert r_ap.status_code == 200
    assert '<dialog class="c-confirm-dialog"' in r_ap.text
    assert "Sofía Lagos (4°B) por Telegram" in r_ap.text
    assert f"#{caso_esperando_decision}" in r_ap.text
    assert "Fuente:" in r_ap.text
    assert esperado_aprobar in r_ap.text
    assert "inspección" in r_ap.text.lower()

    # Modificar sin número en el texto: ejecucion.mensaje_aprobado antepone "Reclamo #N:" y agrega "Fuente: …".
    editado = "El jueves a las 10 pasa el plomero a revisar tu baño."
    r_mod = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "MODIFICAR", "mensaje_modificar": editado},
        headers=HX,
    )
    assert r_mod.status_code == 200
    assert f"Reclamo #{caso_esperando_decision}:" in r_mod.text
    assert ejecucion.mensaje_aprobado(det.caso, det.dictamen, editado) in r_mod.text

    # Rechazar sin respuesta al vecino.
    motivo = "Ya hay una inspección programada para la montante."
    r_rech = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "RECHAZAR", "motivo": motivo, "mensaje_rechazar": ""},
        headers=HX,
    )
    assert r_rech.status_code == 200
    assert "No se le envía ningún mensaje al vecino." in r_rech.text
    assert motivo in r_rech.text


def test_vc060_aviso_vecino_sin_telegram_vinculado(cliente_admin, caso_esperando_decision, post_csrf):
    """VC-060: vecino sin vínculo → aviso de cola; con vínculo → no aparece."""
    aviso = "Este vecino no tiene Telegram vinculado: el mensaje queda en cola hasta que escriba al bot."

    # En la fixture caso_esperando_decision, Sofía Lagos ya compartió su teléfono (chat vinculado).
    r_vinculado = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "APROBAR"},
        headers=HX,
    )
    assert r_vinculado.status_code == 200
    assert aviso not in r_vinculado.text

    # Quitamos el vínculo de Telegram en la base para probar el caso sin vínculo.
    conn = get_conn()
    conn.execute("DELETE FROM vinculos_canal WHERE telefono = '+5491100000402'")
    conn.commit()

    r_sin = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "APROBAR"},
        headers=HX,
    )
    assert r_sin.status_code == 200
    assert aviso in r_sin.text


def test_vc061_abrir_y_cancelar_dialogo_no_registra_nada(cliente_admin, caso_esperando_decision, post_csrf):
    """VC-061: abrir el diálogo y cancelarlo no modifica decisiones ni el estado del caso."""
    conn = get_conn()
    r = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/vista-previa",
        {"accion": "APROBAR"},
        headers=HX,
    )
    assert r.status_code == 200
    assert 'data-confirm-dialog="auto"' in r.text
    assert 'data-dialog-cerrar=""' in r.text
    assert "Cancelar" in r.text

    (n_dec,) = conn.execute("SELECT COUNT(*) FROM decisiones WHERE caso_id = ?", (caso_esperando_decision,)).fetchone()
    assert n_dec == 0
    det = servicio.detalle_caso(sesion_demo(), caso_esperando_decision)
    assert det.caso.estado is EstadoCaso.PENDIENTE_APROBACION


def test_vc062_confirmar_aprobacion_registra_autor_de_sesion_y_dispara_toast(
    cliente_admin, caso_esperando_decision, post_csrf,
):
    """VC-062: confirmar aprobación guarda decisión con el email de la sesión (ignorando autor
    forjado), deja el caso APROBADO (en curso hasta que se cierre, change seguimiento-casos) y dispara
    el toast 'Caso #N: Aprobado · en curso'."""
    r = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/decision",
        {"accion": "APROBAR", "mensaje_final": "", "motivo": "", "admin_id": "forjado@evil.test"},
        headers=HX,
    )
    assert r.status_code == 200
    assert json.loads(r.headers["HX-Trigger"]) == {
        "toast": {"mensaje": f"Caso #{caso_esperando_decision}: Aprobado · en curso"},
    }
    assert 'id="caso-decision"' in r.text and 'hx-swap-oob="outerHTML"' in r.text
    assert "Aprobado" in r.text
    assert "Tu decisión" not in r.text

    conn = get_conn()
    filas = conn.execute(
        "SELECT accion, admin_id FROM decisiones WHERE caso_id = ?", (caso_esperando_decision,),
    ).fetchall()
    assert len(filas) == 1
    assert filas[0]["accion"] == "APROBAR"
    assert filas[0]["admin_id"] == "admin@demo.eliseo.test"

    det = servicio.detalle_caso(sesion_demo(), caso_esperando_decision)
    assert det.caso.estado is EstadoCaso.APROBADO


def test_vc062_confirmar_rechazo_sin_htmx_redirige_con_toast(cliente_admin, caso_esperando_decision, post_csrf):
    """Confirmar rechazo sin HTMX redirige 303 al caso con toast 'Caso #N: Rechazado'."""
    r = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/decision",
        {"accion": "RECHAZAR", "motivo": "No corresponde al consorcio.", "mensaje_final": ""},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == f"/casos/{caso_esperando_decision}"
    pagina = cliente_admin.get(r.headers["location"]).text
    assert f"Caso #{caso_esperando_decision}: Rechazado" in pagina
    assert "No corresponde al consorcio." in pagina


def test_vc063_repetir_decision_es_idempotente(cliente_admin, caso_esperando_decision, post_csrf):
    """VC-063: repetir POST /decision ya aplicado devuelve el mensaje de FR-063 sin duplicar
    filas en decisiones ni en outbox."""
    conn = get_conn()
    r1 = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/decision",
        {"accion": "APROBAR", "mensaje_final": "", "motivo": ""},
        headers=HX,
    )
    assert r1.status_code == 200
    (dec_antes,) = conn.execute("SELECT COUNT(*) FROM decisiones WHERE caso_id = ?", (caso_esperando_decision,)).fetchone()
    (out_antes,) = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()

    r2 = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/decision",
        {"accion": "APROBAR", "mensaje_final": "", "motivo": ""},
        headers=HX,
    )
    assert r2.status_code == 200
    esperado = f"El caso #{caso_esperando_decision} ya tenía una decisión: no se ejecutó nada de nuevo."
    assert esperado in r2.text
    assert json.loads(r2.headers["HX-Trigger"]) == {"toast": {"mensaje": esperado}}

    (dec_despues,) = conn.execute("SELECT COUNT(*) FROM decisiones WHERE caso_id = ?", (caso_esperando_decision,)).fetchone()
    (out_despues,) = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()
    assert dec_despues == dec_antes
    assert out_despues == out_antes


def test_vc117_error_en_servicio_decidir_deja_dialogo_abierto_y_value_error_da_fr063(
    cliente_admin, caso_esperando_decision, post_csrf, monkeypatch,
):
    """VC-117: RuntimeError en servicio.decidir mantiene el diálogo abierto con alert danger y
    enlace de recarga; ValueError muestra el mensaje de FR-063."""
    def falla_runtime(*args, **kwargs):
        raise RuntimeError("fallo simulado en el grafo")

    monkeypatch.setattr(servicio, "decidir", falla_runtime)
    r = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/decision",
        {"accion": "APROBAR", "mensaje_final": "", "motivo": ""},
        headers=HX,
    )
    assert r.status_code == 200
    assert '<dialog class="c-confirm-dialog"' in r.text
    assert " open" in r.text
    assert "c-alert--danger" in r.text
    assert "No se pudo ejecutar la decisión. Revisá el estado del caso antes de reintentar." in r.text
    assert f'href="/casos/{caso_esperando_decision}"' in r.text

    def falla_value_error(*args, **kwargs):
        raise ValueError("ya decidido")

    monkeypatch.setattr(servicio, "decidir", falla_value_error)
    r_val = post_csrf(
        cliente_admin,
        f"/casos/{caso_esperando_decision}/decision",
        {"accion": "APROBAR", "mensaje_final": "", "motivo": ""},
        headers=HX,
    )
    assert r_val.status_code == 200
    assert f"El caso #{caso_esperando_decision} ya tenía una decisión: no se ejecutó nada de nuevo." in r_val.text


def test_csrf_y_aislamiento_en_vista_previa_y_decision(
    cliente_admin, caso_esperando_decision, fabrica_clientes, edificios_extra, ingresar, post_csrf,
):
    """BR-004 y FR-010: sin CSRF → 403; otra administración → 404."""
    assert cliente_admin.post(
        f"/casos/{caso_esperando_decision}/vista-previa", data={"accion": "APROBAR"},
    ).status_code == 403
    assert cliente_admin.post(
        f"/casos/{caso_esperando_decision}/decision", data={"accion": "APROBAR"},
    ).status_code == 403

    otro = fabrica_clientes()
    assert ingresar(otro, *edificios_extra["CUENTA_PEREYRA"]).status_code == 303
    assert post_csrf(otro, f"/casos/{caso_esperando_decision}/vista-previa", {"accion": "APROBAR"}).status_code == 404
    assert post_csrf(otro, f"/casos/{caso_esperando_decision}/decision", {"accion": "APROBAR"}).status_code == 404
