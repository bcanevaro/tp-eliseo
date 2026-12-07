"""Página Expensas (change expensas-panel): ver lo emitido, preparar y emitir una liquidación, cuentas
corrientes y aislamiento entre administraciones."""
from __future__ import annotations

import re

from eliseo import expensas as exp
from eliseo.plataforma.db import get_conn

NBSP = " "


def _texto(r) -> str:
    return r.text.replace(NBSP, " ")


def test_sin_sesion_va_al_ingreso(cliente):
    r = cliente.get("/expensas", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/ingreso"


def test_desde_la_ficha_del_edificio(cliente_admin):
    ficha = cliente_admin.get("/edificios/R4520").text
    assert 'href="/edificios/R4520/expensas">Expensas<' in ficha
    r = cliente_admin.get("/edificios/R4520/expensas", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/expensas"


def test_muestra_la_ultima_liquidacion_emitida(cliente_admin):
    r = cliente_admin.get("/expensas")
    texto = _texto(r)
    assert r.status_code == 200 and 'class="p-expensas"' in texto
    assert re.search(r'c-nav-pills__item--active" href="/expensas\?periodo=2026-10" aria-current="page">Octubre 2026<', texto)
    assert "Gastos de octubre de 2026" in texto and "Reemplazo de la botonera del ascensor" in texto
    assert "FAC-0108" in texto and "Total: $ 2.720.775,00" in texto
    assert texto.count('class="c-metric-tile"') == 4
    assert "1 unidad debe" in texto and "Debe $" in texto
    assert 'href="/expensas/unidades/R4520-3A"' in texto
    # El período que toca preparar, como acción.
    assert "Preparar la liquidación de noviembre de 2026" in texto
    # Septiembre se puede abrir desde la navegación.
    assert "Gastos de septiembre de 2026" in _texto(cliente_admin.get("/expensas?periodo=2026-09"))


def test_preparar_agregar_y_emitir(cliente_admin, post_csrf):
    r = post_csrf(cliente_admin, "/expensas/preparar", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/expensas?periodo=2026-11"
    pagina = _texto(cliente_admin.get("/expensas"))
    assert "Liquidación de noviembre de 2026 en preparación" in pagina
    assert "Noviembre 2026 · borrador" in pagina and "Sueldo y cargas sociales del encargado" in pagina
    assert "Preparar la liquidación" not in pagina  # hay un borrador abierto
    assert "Cómo se reparte" in pagina and 'id="dialogo-emitir"' in pagina

    r = post_csrf(cliente_admin, "/expensas/gastos", {"rubro": "Mantenimiento", "concepto": "Abono del ascensor",
                                                     "monto": "190.000", "proveedor": "Ascensores Del Plata SRL",
                                                     "fecha_factura": "2026-11-05"}, headers={"HX-Request": "true"})
    assert r.status_code == 200 and "<html" not in r.text and "Abono del ascensor" in r.text
    assert "HX-Trigger" in r.headers and "FAC-0110" in r.text

    r = post_csrf(cliente_admin, "/expensas/emitir", {"fecha_emision": "2026-12-01", "vencimiento": "2026-12-10"},
                  follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/expensas?periodo=2026-11"
    pagina = _texto(cliente_admin.get(r.headers["location"]))
    assert "Emitiste la liquidación de noviembre de 2026" in pagina
    assert "Emitida el 01/12/2026" in pagina and "Preparar la liquidación de diciembre de 2026" in pagina


def test_gasto_invalido_vuelve_con_el_error_y_lo_escrito(cliente_admin, post_csrf):
    post_csrf(cliente_admin, "/expensas/preparar")
    r = post_csrf(cliente_admin, "/expensas/gastos", {"rubro": "Servicios", "concepto": "Luz", "monto": "mucho"})
    assert r.status_code == 422
    assert "Escribí el monto en pesos" in r.text and 'value="mucho"' in r.text and 'value="Luz"' in r.text


def test_quitar_un_gasto(cliente_admin, post_csrf):
    post_csrf(cliente_admin, "/expensas/preparar")
    linea = exp.borrador(get_conn(), "R4520")["lineas"][0]
    r = post_csrf(cliente_admin, f"/expensas/gastos/{linea['id']}/quitar", headers={"HX-Request": "true"})
    assert r.status_code == 200 and linea["concepto"] not in r.text.split("Quitaste")[0]
    assert len(exp.borrador(get_conn(), "R4520")["lineas"]) == 1


def test_emision_con_fechas_invalidas_reabre_el_dialogo(cliente_admin, post_csrf):
    post_csrf(cliente_admin, "/expensas/preparar")
    r = post_csrf(cliente_admin, "/expensas/emitir", {"fecha_emision": "2026-12-10", "vencimiento": "2026-12-01"})
    assert r.status_code == 422 and "El vencimiento no puede ser anterior a la emisión." in r.text
    assert re.search(r'id="dialogo-emitir"[^>]*data-confirm-dialog="auto"', r.text)


def test_descartar(cliente_admin, post_csrf):
    post_csrf(cliente_admin, "/expensas/preparar")
    r = post_csrf(cliente_admin, "/expensas/descartar", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/expensas"
    pagina = _texto(cliente_admin.get("/expensas"))
    assert "Descartaste la liquidación de noviembre de 2026." in pagina and "borrador" not in pagina


def test_cuenta_corriente_y_pago(cliente_admin, post_csrf):
    r = cliente_admin.get("/expensas/unidades/R4520-3A")
    texto = _texto(r)
    assert r.status_code == 200 and 'class="p-expensas-unidad"' in texto
    assert "Cuenta corriente de 3°A" in texto and "Expensa 10/2026" in texto and "Debe $" in texto
    deuda = exp.cuentas(get_conn(), "R4520")
    saldo = next(c["saldo"] for c in deuda if c["unidad_id"] == "R4520-3A")
    r = post_csrf(cliente_admin, "/expensas/unidades/R4520-3A/pagos",
                  {"monto": f"{saldo:.2f}".replace(".", ","), "fecha": "2026-12-05"}, follow_redirects=False)
    assert r.status_code == 303
    texto = _texto(cliente_admin.get("/expensas/unidades/R4520-3A"))
    assert "Registraste un pago" in texto and "Pago de expensas" in texto and "Al día" in texto
    r = post_csrf(cliente_admin, "/expensas/unidades/R4520-3A/pagos", {"monto": "", "fecha": "2026-12-05"})
    assert r.status_code == 422 and "Escribí el monto en pesos" in r.text


def test_una_unidad_de_otro_edificio_no_existe(cliente_admin, edificios_extra):
    assert cliente_admin.get("/expensas/unidades/NO-EXISTE").status_code == 404


def test_cada_administracion_ve_solo_lo_suyo(fabrica_clientes, edificios_extra, ingresar, post_csrf):
    pereyra = fabrica_clientes()
    ingresar(pereyra, *edificios_extra["CUENTA_PEREYRA"])
    assert pereyra.get("/expensas/unidades/R4520-3A").status_code == 404
    assert pereyra.get("/edificios/R4520/expensas", follow_redirects=False).status_code == 404
    pagina = _texto(pereyra.get("/expensas"))
    assert "Todavía no hay liquidaciones" in pagina and "Rivadavia" not in pagina


def test_un_edificio_nuevo_arranca_sin_liquidaciones(cliente_admin, edificios_extra, post_csrf):
    post_csrf(cliente_admin, "/edificio-activo", {"consorcio_id": edificios_extra["CORRIENTES"], "origen": "/expensas"})
    pagina = _texto(cliente_admin.get("/expensas"))
    assert "Todavía no hay liquidaciones" in pagina and "Preparar la liquidación" in pagina
    post_csrf(cliente_admin, "/expensas/preparar")
    pagina = _texto(cliente_admin.get("/expensas"))
    assert "Todavía no hay gastos" in pagina and "Agregá al menos un gasto para poder emitirla." in pagina


def test_cambiar_de_edificio_desde_una_cuenta_vuelve_a_expensas(cliente_admin, edificios_extra, post_csrf):
    r = post_csrf(cliente_admin, "/edificio-activo", {"consorcio_id": edificios_extra["CORRIENTES"],
                                                       "origen": "/expensas/unidades/R4520-3A"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/expensas"


# ---------------------------------------------------------------- correcciones (expensas-correcciones)

def test_corregir_una_emitida_la_vuelve_a_preparacion(cliente_admin, post_csrf):
    texto = _texto(cliente_admin.get("/expensas?periodo=2026-10"))
    assert "Corregir esta liquidación" in texto and 'id="dialogo-reabrir"' in texto
    assert 'name="periodo" value="2026-10"' in texto
    r = post_csrf(cliente_admin, "/expensas/reabrir", {"periodo": "2026-10"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/expensas?periodo=2026-10"
    texto = _texto(cliente_admin.get("/expensas?periodo=2026-10"))
    assert "volvió a preparación" in texto and "Octubre 2026 · borrador" in texto
    # Con una en preparación no se reabre otra ni se ofrece.
    texto = _texto(cliente_admin.get("/expensas?periodo=2026-09"))
    assert 'id="dialogo-reabrir"' not in texto and "primero emití o descartá" in texto
    r = post_csrf(cliente_admin, "/expensas/reabrir", {"periodo": "2026-09"}, follow_redirects=False)
    assert r.status_code == 303
    assert "Ya hay una liquidación en preparación" in _texto(cliente_admin.get("/expensas?periodo=2026-09"))


def test_anular_un_pago_y_registrar_un_ajuste(cliente_admin, post_csrf):
    post_csrf(cliente_admin, "/expensas/unidades/R4520-2B/pagos", {"monto": "10.000", "fecha": "2026-12-05"})
    pago = exp.movimientos(get_conn(), "R4520-2B")[-1]
    texto = _texto(cliente_admin.get("/expensas/unidades/R4520-2B"))
    assert f'action="/expensas/unidades/R4520-2B/pagos/{pago.id}/anular"' in texto
    assert "Registrar un ajuste" in texto and 'name="sentido"' in texto
    r = post_csrf(cliente_admin, f"/expensas/unidades/R4520-2B/pagos/{pago.id}/anular", follow_redirects=False)
    assert r.status_code == 303
    texto = _texto(cliente_admin.get("/expensas/unidades/R4520-2B"))
    assert "Anulaste el pago de $ 10.000,00" in texto and "Pago de expensas (anulado)" in texto
    assert "Anulación del pago del 05/12/2026" in texto
    assert f"/pagos/{pago.id}/anular" not in texto  # ya no se ofrece
    r = post_csrf(cliente_admin, f"/expensas/unidades/R4520-2B/pagos/{pago.id}/anular")
    assert r.status_code == 422 and "ya está anulado" in r.text

    r = post_csrf(cliente_admin, "/expensas/unidades/R4520-2B/ajustes",
                  {"sentido": "credito", "monto": "2.500", "fecha": "2026-12-06", "motivo": "Bonificación"},
                  follow_redirects=False)
    assert r.status_code == 303
    texto = _texto(cliente_admin.get("/expensas/unidades/R4520-2B"))
    assert "Registraste un crédito de $ 2.500,00" in texto and "Ajuste: Bonificación" in texto
    r = post_csrf(cliente_admin, "/expensas/unidades/R4520-2B/ajustes",
                  {"sentido": "cargo", "monto": "2.500", "fecha": "2026-12-06", "motivo": ""})
    assert r.status_code == 422 and "motivo del ajuste" in r.text and 'value="2.500"' in r.text


def test_no_se_anula_el_pago_de_otra_unidad(cliente_admin, post_csrf):
    pago = next(m for m in exp.movimientos(get_conn(), "R4520-1A") if m.tipo == exp.PAGO)
    r = post_csrf(cliente_admin, f"/expensas/unidades/R4520-3A/pagos/{pago.id}/anular")
    assert r.status_code == 422 and "no es un pago de esta unidad" in r.text

