"""Página Consumo de IA (spec consumo-llm): resumen del edificio activo, períodos y aislamiento."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from eliseo.panel.consumo import ZONA
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from eliseo.web import i18n

NBSP = " "


def _registrar(dias_atras: int = 0, consorcio_id: str = "R4520", **kw):
    datos = {"componente": "documental", "modelo": "gpt-4.1", "tokens_entrada": 4000, "tokens_salida": 300,
             "costo_usd": 0.0104, "turno": "t1"} | kw
    # Mediodía del día de hoy en Argentina: el panel arma los períodos con la fecha de Buenos Aires, así
    # que con "hoy" en UTC el registro caía mañana entre las 21 y las 24 h de Argentina (y fallaba en CI).
    ahora = datetime.now(ZONA).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=dias_atras)
    escritura.registrar_consumo(get_conn(), consorcio_id=consorcio_id, ahora=ahora, **datos)


def test_sin_sesion_va_al_ingreso(cliente):
    r = cliente.get("/consumo", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/ingreso"


def test_navegacion_y_estado_vacio(cliente_admin):
    r = cliente_admin.get("/consumo")
    assert r.status_code == 200 and 'class="p-consumo"' in r.text
    assert re.search(r'c-nav-pills__item--active" href="/consumo" aria-current="page">Consumo<', r.text)
    assert "Todavía no hay consumo en este período" in r.text
    assert "c-metric-tile" not in r.text
    assert "Cómo se calcula" in r.text


def test_resumen_con_datos(cliente_admin):
    _registrar(0, turno="a")
    _registrar(1, turno="b", componente="intake", modelo="gpt-4.1-mini", tokens_entrada=1000, tokens_salida=100,
               costo_usd=0.00056)
    _registrar(2, turno=None, caso_id=None, componente="mediador", costo_usd=0.02)
    r = cliente_admin.get("/consumo")
    texto = r.text.replace(NBSP, " ")
    assert texto.count('class="c-metric-tile"') == 5
    assert "US$ 0,0310" in texto  # 0,0104 + 0,00056 + 0,02
    assert "Búsqueda en reglamento y actas" in texto and "Dictámenes de reclamos" in texto
    assert "Clasificación de mensajes" in texto
    assert texto.count('class="c-bar-chart__columna') == 30
    assert "en Consorcio Rivadavia 4520." in texto
    assert "US$ 2,00 entrada · US$ 8,00 salida" in texto
    assert "Sin precio" not in texto


def test_modelo_sin_precio_avisa(cliente_admin):
    _registrar(0, modelo="modelo-nuevo", costo_usd=None)
    r = cliente_admin.get("/consumo")
    assert "Sin precio" in r.text
    assert "1 llamada usó un modelo sin precio configurado" in r.text
    assert 'c-alert--warning' in r.text


def test_periodos(cliente_admin):
    _registrar(40, turno="viejo")
    r = cliente_admin.get("/consumo?periodo=anterior")
    hoy = datetime.now(ZONA).date()
    assert 'href="/consumo?periodo=anterior" aria-current="page"' in r.text
    fin = hoy.replace(day=1) - timedelta(days=1)
    assert f"al {fin:%d/%m/%Y}" in r.text
    assert "Todavía no hay consumo" in cliente_admin.get("/consumo?periodo=30d").text
    # Un período desconocido cae a los últimos 30 días.
    assert 'href="/consumo?periodo=30d" aria-current="page"' in cliente_admin.get("/consumo?periodo=x").text


def test_cada_administracion_ve_solo_su_consumo(fabrica_clientes, edificios_extra, ingresar):
    _registrar(0, consorcio_id=edificios_extra["CORRIENTES"], costo_usd=1.5)
    pereyra = fabrica_clientes()
    ingresar(pereyra, *edificios_extra["CUENTA_PEREYRA"])
    r = pereyra.get("/consumo")
    assert "Todavía no hay consumo en este período" in r.text and "Corrientes" not in r.text
    mendez = fabrica_clientes()
    ingresar(mendez)
    mendez.get(f"/edificios/{edificios_extra['CORRIENTES']}")  # deja Corrientes como activo
    texto = mendez.get("/consumo").text.replace(NBSP, " ")
    assert "en Consorcio Corrientes 1200." in texto and "US$ 1,50" in texto


def test_solo_el_consumo_del_edificio_activo(fabrica_clientes, edificios_extra, ingresar):
    _registrar(0, consorcio_id=edificios_extra["CORRIENTES"], costo_usd=1.5)
    _registrar(0, consorcio_id=edificios_extra["RIVADAVIA"], costo_usd=0.25)
    c = fabrica_clientes()
    ingresar(c)
    c.get(f"/edificios/{edificios_extra['RIVADAVIA']}")
    texto = c.get("/consumo").text.replace(NBSP, " ")
    assert "US$ 0,2500" in texto and "US$ 1,50" not in texto and "US$ 1,7500" not in texto


def test_una_ruta_dos_respuestas(cliente_admin):
    completa = cliente_admin.get("/consumo")
    fragmento = cliente_admin.get("/consumo", headers={"HX-Request": "true"})
    assert "<html" in completa.text and "<html" not in fragmento.text and 'class="p-consumo"' in fragmento.text


def test_formatos_de_dinero():
    assert i18n.usd(0.01234) == f"US${NBSP}0,0123"
    assert i18n.usd(1234.5) == f"US${NBSP}1.234,50"
    assert i18n.usd(0.4, decimales=2) == f"US${NBSP}0,40"
    assert i18n.usd(0.00001) == f"< US${NBSP}0,0001"
    assert i18n.usd(None) == "—"
    assert i18n.entero(1234567) == "1.234.567" and i18n.porcentaje(12.34) == "12,3 %"
