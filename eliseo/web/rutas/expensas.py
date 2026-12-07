"""Expensas del edificio activo (change expensas-panel).

    GET  /expensas?periodo=AAAA-MM            la liquidación del período (sin período: el borrador o la última)
    GET  /edificios/{id}/expensas              activa el edificio y va a /expensas
    POST /expensas/preparar                    abre el borrador del período que toca liquidar
    POST /expensas/gastos                      agrega un gasto al borrador (con o sin factura)
    POST /expensas/gastos/{linea_id}/quitar    lo saca del borrador
    POST /expensas/emitir                      emite el borrador (confirm_dialog con las fechas)
    POST /expensas/descartar                   borra el borrador (confirm_dialog destructivo)
    POST /expensas/reabrir                     vuelve a borrador una emitida para corregirla (periodo)
    GET  /expensas/unidades/{unidad_id}        cuenta corriente de una unidad
    POST /expensas/unidades/{unidad_id}/pagos  registra un pago
    POST /expensas/unidades/{unidad_id}/pagos/{movimiento_id}/anular   anula un pago mal cargado
    POST /expensas/unidades/{unidad_id}/ajustes                        cargo o crédito con su motivo

Agregar y quitar gastos responden con el bloque #expensas-contenido por HTMX; sin HTMX (y para preparar,
emitir y descartar), 303 a la página con el aviso, o la página con el error (422).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.panel import expensas as panel_exp
from eliseo.panel import padron
from eliseo.panel.padron import DatoInvalido
from eliseo.web import expensas as presentacion
from eliseo.web import sesion as ses
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.sesion import disparar_toast, es_htmx, requiere_edificio, sesion_actual, toast_despues

router = APIRouter()


def _url(periodo: str | None) -> str:
    return f"/expensas?periodo={periodo}" if periodo else "/expensas"


def _pagina(request: Request, ctx: dict, status_code: int = 200):
    plantilla = "partials/expensas_contenido.html" if es_htmx(request) else "pages/expensas.html"
    return render(request, plantilla, ctx, status_code=status_code)


def _volver(request: Request, sesion: Sesion, consorcio_id: str, periodo: str | None, toast: str):
    """Después de una acción que salió bien: el bloque por HTMX (con el aviso) o 303 a la página."""
    if es_htmx(request):
        r = render(request, "partials/expensas_contenido.html", presentacion.contexto(sesion, consorcio_id, periodo))
        return disparar_toast(r, toast)
    toast_despues(request, toast)
    return RedirectResponse(_url(periodo), status_code=303)


@router.get("/expensas")
def ver(request: Request, periodo: str | None = None, sesion: Sesion = Depends(sesion_actual),
        consorcio_id: str = Depends(requiere_edificio)):
    return _pagina(request, presentacion.contexto(sesion, consorcio_id, periodo))


@router.get("/edificios/{consorcio_id}/expensas")
def ir_a_expensas(request: Request, consorcio_id: str, sesion: Sesion = Depends(sesion_actual)):
    datos = padron.consorcio(sesion, consorcio_id)
    ses.activar_edificio_de(request, sesion, datos)
    return RedirectResponse("/expensas", status_code=303)


@router.post("/expensas/preparar")
def preparar(request: Request, sesion: Sesion = Depends(sesion_actual),
             consorcio_id: str = Depends(requiere_edificio)):
    try:
        b = panel_exp.preparar(sesion, consorcio_id)
    except DatoInvalido as e:
        toast_despues(request, str(e))
        return RedirectResponse("/expensas", status_code=303)
    toast_despues(request, _("Abriste la liquidación de %(periodo)s.", periodo=presentacion.frase_periodo(b["periodo"])))
    return RedirectResponse(_url(b["periodo"]), status_code=303)


@router.post("/expensas/gastos")
def agregar_gasto(request: Request, rubro: str = Form(""), concepto: str = Form(""), monto: str = Form(""),
                  proveedor: str = Form(""), fecha_factura: str = Form(""), sesion: Sesion = Depends(sesion_actual),
                  consorcio_id: str = Depends(requiere_edificio)):
    form = {"rubro": rubro, "concepto": concepto, "monto": monto, "proveedor": proveedor,
            "fecha_factura": fecha_factura}
    try:
        panel_exp.agregar_gasto(sesion, consorcio_id, rubro=rubro, concepto=concepto, monto_texto=monto,
                                proveedor=proveedor, fecha_factura=fecha_factura)
    except DatoInvalido as e:
        return _pagina(request, presentacion.contexto(sesion, consorcio_id, form_gasto=form, error_gasto=str(e)),
                       status_code=422)
    b = panel_exp.borrador(sesion, consorcio_id)
    return _volver(request, sesion, consorcio_id, b["periodo"],
                   _("Agregaste «%(concepto)s».", concepto=" ".join(concepto.split())))


@router.post("/expensas/gastos/{linea_id}/quitar")
def quitar_gasto(request: Request, linea_id: int, sesion: Sesion = Depends(sesion_actual),
                 consorcio_id: str = Depends(requiere_edificio)):
    try:
        linea = panel_exp.quitar_gasto(sesion, consorcio_id, linea_id)
    except DatoInvalido as e:
        return _pagina(request, presentacion.contexto(sesion, consorcio_id, error_gasto=str(e)), status_code=422)
    b = panel_exp.borrador(sesion, consorcio_id)
    return _volver(request, sesion, consorcio_id, b["periodo"] if b else None,
                   _("Quitaste «%(concepto)s».", concepto=linea["concepto"]))


@router.post("/expensas/emitir")
def emitir(request: Request, fecha_emision: str = Form(""), vencimiento: str = Form(""),
           sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    try:
        liq = panel_exp.emitir(sesion, consorcio_id, fecha_emision=fecha_emision, vencimiento=vencimiento)
    except DatoInvalido as e:
        form = {"fecha_emision": fecha_emision, "vencimiento": vencimiento}
        return render(request, "pages/expensas.html",
                      presentacion.contexto(sesion, consorcio_id, error_emision=str(e), abrir_emision=True,
                                            form_emision=form), status_code=422)
    toast_despues(request, _("Emitiste la liquidación de %(periodo)s: ya la ven los vecinos.",
                             periodo=presentacion.frase_periodo(liq["periodo"])))
    return RedirectResponse(_url(liq["periodo"]), status_code=303)


@router.post("/expensas/descartar")
def descartar(request: Request, sesion: Sesion = Depends(sesion_actual),
              consorcio_id: str = Depends(requiere_edificio)):
    try:
        periodo = panel_exp.descartar(sesion, consorcio_id)
    except DatoInvalido as e:
        toast_despues(request, str(e))
        return RedirectResponse("/expensas", status_code=303)
    toast_despues(request, _("Descartaste la liquidación de %(periodo)s.", periodo=presentacion.frase_periodo(periodo)))
    return RedirectResponse("/expensas", status_code=303)


@router.post("/expensas/reabrir")
def reabrir(request: Request, periodo: str = Form(""), sesion: Sesion = Depends(sesion_actual),
            consorcio_id: str = Depends(requiere_edificio)):
    try:
        liq = panel_exp.reabrir(sesion, consorcio_id, periodo)
    except DatoInvalido as e:
        toast_despues(request, str(e))
        return RedirectResponse(_url(periodo or None), status_code=303)
    toast_despues(request, _("La liquidación de %(periodo)s volvió a preparación: corregila y emitila de nuevo.",
                             periodo=presentacion.frase_periodo(liq["periodo"])))
    return RedirectResponse(_url(liq["periodo"]), status_code=303)


@router.get("/expensas/unidades/{unidad_id}")
def cuenta(request: Request, unidad_id: str, sesion: Sesion = Depends(sesion_actual),
           consorcio_id: str = Depends(requiere_edificio)):
    return render(request, "pages/expensas_unidad.html", presentacion.contexto_unidad(sesion, consorcio_id, unidad_id))


@router.post("/expensas/unidades/{unidad_id}/pagos")
def registrar_pago(request: Request, unidad_id: str, monto: str = Form(""), fecha: str = Form(""),
                   sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    try:
        valor = panel_exp.registrar_pago(sesion, consorcio_id, unidad_id, monto_texto=monto, fecha=fecha)
    except DatoInvalido as e:
        ctx = presentacion.contexto_unidad(sesion, consorcio_id, unidad_id, form_pago={"monto": monto, "fecha": fecha},
                                           error_pago=str(e))
        return render(request, "pages/expensas_unidad.html", ctx, status_code=422)
    u = panel_exp.unidad(sesion, consorcio_id, unidad_id)
    toast_despues(request, _("Registraste un pago de %(monto)s de %(unidad)s.",
                             monto=presentacion.pesos(valor), unidad=u["unidad"]))
    return RedirectResponse(f"/expensas/unidades/{unidad_id}", status_code=303)


@router.post("/expensas/unidades/{unidad_id}/pagos/{movimiento_id}/anular")
def anular_pago(request: Request, unidad_id: str, movimiento_id: int, sesion: Sesion = Depends(sesion_actual),
                consorcio_id: str = Depends(requiere_edificio)):
    try:
        valor = panel_exp.anular_pago(sesion, consorcio_id, unidad_id, movimiento_id)
    except DatoInvalido as e:
        ctx = presentacion.contexto_unidad(sesion, consorcio_id, unidad_id, error_movimientos=str(e))
        return render(request, "pages/expensas_unidad.html", ctx, status_code=422)
    toast_despues(request, _("Anulaste el pago de %(monto)s. Si el monto era otro, registrá el pago correcto.",
                             monto=presentacion.pesos(valor)))
    return RedirectResponse(f"/expensas/unidades/{unidad_id}", status_code=303)


@router.post("/expensas/unidades/{unidad_id}/ajustes")
def registrar_ajuste(request: Request, unidad_id: str, sentido: str = Form(""), monto: str = Form(""),
                     fecha: str = Form(""), motivo: str = Form(""), sesion: Sesion = Depends(sesion_actual),
                     consorcio_id: str = Depends(requiere_edificio)):
    try:
        valor = panel_exp.registrar_ajuste(sesion, consorcio_id, unidad_id, sentido=sentido, monto_texto=monto,
                                           fecha=fecha, motivo=motivo)
    except DatoInvalido as e:
        form = {"sentido": sentido or "cargo", "monto": monto, "fecha": fecha, "motivo": motivo}
        ctx = presentacion.contexto_unidad(sesion, consorcio_id, unidad_id, form_ajuste=form, error_ajuste=str(e))
        return render(request, "pages/expensas_unidad.html", ctx, status_code=422)
    texto = (_("Registraste un cargo de %(monto)s.", monto=presentacion.pesos(valor)) if sentido == "cargo"
             else _("Registraste un crédito de %(monto)s.", monto=presentacion.pesos(valor)))
    toast_despues(request, texto)
    return RedirectResponse(f"/expensas/unidades/{unidad_id}", status_code=303)
