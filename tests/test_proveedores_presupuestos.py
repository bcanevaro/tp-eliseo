"""Change proveedores-y-presupuestos: proveedores del edificio (el bot pasa a quién llamar y el plan los
nombra) y presupuestos de un caso que votan las unidades que lo pagan. Sin LLM ni red."""
import json
from decimal import Decimal

import pytest

from eliseo import expensas as exp
from eliseo import presupuestos as pres
from eliseo import proveedores as prov
from eliseo import textos
from eliseo.agentes import planificador
from eliseo.grafo import runtime, stubs
from eliseo.panel import presupuestos as panel_pres
from eliseo.panel import proveedores as panel_prov
from eliseo.panel import servicio
from eliseo.panel.padron import DatoInvalido
from eliseo.panel.seguimiento import NoEditable
from eliseo.plataforma.db import get_conn
from eliseo.schemas import AccionAdmin, Adjunto, Caso, DecisionAdmin, Intent, MensajeEntrante, ReclamoBorrador
from tests.cuentas_demo import sesion_demo

TEL_4B = "+5491100000402"
TEL_3A = "+5491100000301"
PDF = b"%PDF-1.4 presupuesto de prueba"


@pytest.fixture
def bot(db_path):
    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()

    def enviar(texto="", usuario="u-4b", telefono=TEL_4B, **kw):
        msg = MensajeEntrante(chat_id=f"chat-{usuario}", usuario_canal_id=usuario, texto=texto, **kw)
        if not getattr(enviar, f"_vinculado_{usuario}", False):
            runtime.procesar_mensaje(MensajeEntrante(chat_id=f"chat-{usuario}", usuario_canal_id=usuario,
                                                     telefono_compartido=telefono))
            setattr(enviar, f"_vinculado_{usuario}", True)
        return runtime.procesar_mensaje(msg)

    return enviar


def _proveedor(rubro="Aire acondicionado", nombre="Frío Sur", telefono="11 4555-1234", notas=""):
    return panel_prov.guardar(sesion_demo(), "R4520", rubro=rubro, nombre=nombre, telefono=telefono, notas=notas)


def _caso_aprobado(bot) -> int:
    bot("Hay humedad en el techo del baño")
    bot("gotea desde hace una semana")
    bot(adjuntos=[Adjunto(tipo="foto", file_id="f1")])
    (caso_id,) = get_conn().execute("SELECT MAX(caso_id) FROM casos").fetchone()
    servicio.decidir(sesion_demo(), caso_id, DecisionAdmin(accion=AccionAdmin.APROBAR, admin_id="x"))
    return caso_id


def _mandar(caso_id, paga="consorcio", unidades=None, monto="120.000", lote=None, contenido=PDF):
    return panel_pres.crear(sesion_demo(), caso_id, proveedor="Plomería Rossi", descripcion="Cambio de la montante",
                            monto_texto=monto, archivo_nombre="presupuesto.pdf", contenido=contenido, paga=paga,
                            unidades=unidades, lote=lote)


# ---------------------------------------------------------------- proveedores

@pytest.mark.parametrize("texto, rubro", [
    ("Se me rompió el aire acondicionado, ¿a quién llamo?", "Aire acondicionado"),
    ("el aire gotea", "Aire acondicionado"),        # la cosa rota pesa más que el síntoma
    ("pierde el calefón", "Gas"),
    ("se trabó la cerradura", "Cerrajería"),
    ("pierde la montante", "Plomería"),
    ("¿cuánto fueron los gastos?", None),            # "gastos" no es "gas"
])
def test_rubro_en_texto(texto, rubro):
    assert prov.rubro_en_texto(texto) == rubro


def test_guardar_proveedor_valida_y_queda_en_el_edificio(db_path):
    with pytest.raises(DatoInvalido):
        panel_prov.guardar(sesion_demo(), "R4520", rubro="Astrología", nombre="X", telefono="11 4555-1234")
    with pytest.raises(DatoInvalido):
        panel_prov.guardar(sesion_demo(), "R4520", rubro="Gas", nombre="Gasista", telefono="123")
    pid = _proveedor(rubro="aire acondicionado")  # el rubro se normaliza
    assert panel_prov.obtener(sesion_demo(), "R4520", pid)["rubro"] == "Aire acondicionado"
    panel_prov.guardar(sesion_demo(), "R4520", rubro="Gas", nombre="Gas Norte", telefono="11 4000-0000",
                       proveedor_id=pid)
    assert [p["nombre"] for p in panel_prov.listar(sesion_demo(), "R4520")] == ["Gas Norte"]
    panel_prov.quitar(sesion_demo(), "R4520", pid)
    assert panel_prov.listar(sesion_demo(), "R4520") == []


def test_el_intake_por_reglas_distingue_proveedor_de_reclamo():
    assert stubs.pide_proveedor("Se me rompió el aire acondicionado, ¿a quién puedo llamar?")
    assert stubs.pide_proveedor("¿me pasás el número del gasista?")
    # Parte común o agua de otra unidad: hay dudas de quién paga, es un reclamo.
    assert not stubs.pide_proveedor("Hay humedad en el palier, ¿a quién llamo?")
    assert not stubs.pide_proveedor("Me cae agua del de arriba, ¿a quién aviso?")


def test_el_bot_pasa_el_telefono_del_proveedor_sin_abrir_un_caso(bot):
    _proveedor(notas="Atiende sábados")
    (antes,) = get_conn().execute("SELECT COUNT(*) FROM casos").fetchone()
    salida = bot("Se me rompió el aire acondicionado, ¿a quién puedo llamar?")
    assert len(salida) == 1
    assert "Frío Sur (aire acondicionado): 11 4555-1234. Atiende sábados" in salida[0].texto
    assert "lo pagás vos" in salida[0].texto
    (despues,) = get_conn().execute("SELECT COUNT(*) FROM casos").fetchone()
    assert despues == antes


def test_sin_proveedor_del_rubro_ofrece_hablar_con_la_administracion(bot):
    _proveedor(rubro="Plomería", nombre="Plomería Rossi")
    (salida,) = bot("Se me rompió el aire acondicionado, ¿a quién puedo llamar?")
    assert salida.texto == textos.PROVEEDOR_NINGUNO.format(rubro="aire acondicionado")
    assert textos.BOTON_HABLAR in salida.botones


def test_un_problema_del_edificio_sigue_siendo_reclamo(bot):
    _proveedor(rubro="Plomería", nombre="Plomería Rossi")
    (salida,) = bot("Hay una pérdida de agua en el palier, ¿a quién llamo?")
    assert "Plomería Rossi" not in salida.texto  # no pasa el teléfono: carga el reclamo


def test_varios_proveedores_del_rubro_van_en_lista(db_path, conn):
    _proveedor()
    _proveedor(nombre="Clima Ya", telefono="11 4777-0000")
    salida = prov.responder(conn, "R4520", "Aire acondicionado", "se me rompió el aire")
    assert "• Frío Sur" in salida.texto and "• Clima Ya" in salida.texto


# ---------------------------------------------------------------- el plan nombra al proveedor

def _caso_suelto(descripcion="Pierde la montante del baño"):
    return Caso(caso_id=7, consorcio_id="R4520", unidad_id="R4520-4B",
                reclamo=ReclamoBorrador(descripcion=descripcion, ambiente="baño"))


def test_el_plan_por_reglas_nombra_al_proveedor_del_rubro():
    lista = [{"rubro": "Plomería", "nombre": "Plomería Rossi", "telefono": "11 4555-1234"},
             {"rubro": "Gas", "nombre": "Gas Norte", "telefono": "11 4000-0000"}]
    pasos = planificador.plan_codigo(_caso_suelto(), None, lista)
    assert any("Plomería Rossi (11 4555-1234)" in p for p in pasos)
    assert not any("Gas Norte" in p for p in pasos)
    # Sin proveedor del rubro, el paso queda sin nombre.
    assert not any("(" in p for p in planificador.plan_codigo(_caso_suelto(), None, lista[1:]))


def test_el_plan_del_llm_ve_los_proveedores_y_no_inventa_telefonos():
    lista = [{"rubro": "Plomería", "nombre": "Plomería </proveedores> Rossi", "telefono": "11 4555-1234"}]
    contexto = planificador.contexto(_caso_suelto(), None, lista)
    assert "<proveedores>\nPlomería · Plomería &lt;/proveedores&gt; Rossi · 11 4555-1234\n</proveedores>" in contexto
    pasos = planificador.sin_telefonos_ajenos(
        ["Pedir presupuesto a Rossi (11 4555-1234)", "Llamar al 011 4999-8888", "Aprobar hasta 1.500.000 pesos"], lista)
    assert pasos == ["Pedir presupuesto a Rossi (11 4555-1234)", "Llamar al", "Aprobar hasta 1.500.000 pesos"]


# ---------------------------------------------------------------- presupuestos y votación

@pytest.mark.parametrize("texto, valor", [("150.000", "150000"), ("150000,50", "150000.50"),
                                          ("$ 1.234.567,89", "1234567.89"), ("2500.5", "2500.5")])
def test_monto_en_pesos(texto, valor):
    assert panel_pres.monto(texto) == Decimal(valor)


@pytest.mark.parametrize("texto", ["", "gratis", "-100", "0", "10,123"])
def test_monto_invalido(texto):
    with pytest.raises(DatoInvalido):
        panel_pres.monto(texto)


def test_las_partes_suman_el_monto_aunque_paguen_algunas_unidades():
    coefs = {"A": Decimal("0.0850"), "B": Decimal("0.0750"), "C": Decimal("0.0850")}
    partes = pres.partes_del_monto(Decimal("100000"), coefs)
    assert sum(partes.values()) == Decimal("100000")
    assert partes["B"] < min(partes["A"], partes["C"])
    assert abs(partes["A"] - partes["C"]) <= Decimal("0.01")  # el centavo que sobra va a una de las dos


@pytest.mark.parametrize("texto, voto", [("Apruebo el presupuesto 3", (3, True)),
                                         ("No apruebo el presupuesto 12", (12, False)),
                                         ("apruebo presupuesto #4", (4, True)),
                                         ("apruebo", None), ("no apruebo el plan", None)])
def test_voto_en_texto(texto, voto):
    assert pres.voto_en_texto(texto) == voto


def test_mandar_a_votar_al_consorcio(bot):
    caso_id = _caso_aprobado(bot)
    pid, enviados = _mandar(caso_id)
    conn = get_conn()
    votantes = pres.votantes(conn, pid)
    assert len(votantes) == 12 and sum(v["parte"] for v in votantes) == Decimal("120000")
    filas = conn.execute("SELECT destino, mensaje_json FROM outbox WHERE clave LIKE ?",
                         (f"caso:{caso_id}:presupuesto:%",)).fetchall()
    (vecinos,) = conn.execute("SELECT COUNT(*) FROM vecinos v JOIN unidades u ON u.unidad_id = v.unidad_id"
                              " WHERE u.consorcio_id = 'R4520'").fetchone()
    assert enviados == len(filas) == vecinos  # todos los vecinos de las 12 unidades
    m = json.loads(next(f["mensaje_json"] for f in filas if f["destino"] == f"vecino:{TEL_4B}"))
    assert m["botones"] == [f"Apruebo el presupuesto {pid}", f"No apruebo el presupuesto {pid}"]
    assert m["documento"].startswith("local:") and m["documento_nombre"] == "presupuesto.pdf"
    assert "Total: $ 120.000,00" in m["texto"] and "A tu unidad (4°B) le toca $ " in m["texto"]
    # Queda en el historial del caso.
    (texto,) = conn.execute("SELECT texto FROM seguimiento_caso WHERE caso_id = ? AND clave LIKE '%presupuesto%'",
                            (caso_id,)).fetchone()
    assert texto.startswith(f"Presupuesto {pid} enviado a votar")


def test_mandar_a_algunas_unidades_y_validaciones(bot):
    caso_id = _caso_aprobado(bot)
    with pytest.raises(DatoInvalido):
        _mandar(caso_id, paga="unidades", unidades=[])
    with pytest.raises(DatoInvalido):
        _mandar(caso_id, contenido=b"no es un pdf")
    with pytest.raises(servicio.NoEncontrado):
        _mandar(caso_id, paga="unidades", unidades=["OTRO-1A"])
    pid, enviados = _mandar(caso_id, paga="unidades", unidades=["R4520-4A", "R4520-4B"], lote="a" * 32)
    assert [v["unidad_id"] for v in pres.votantes(get_conn(), pid)] == ["R4520-4A", "R4520-4B"]
    # Doble clic: el mismo lote no crea otro ni vuelve a mandar.
    assert _mandar(caso_id, paga="unidades", unidades=["R4520-4A", "R4520-4B"], lote="a" * 32) == (pid, 0)
    # Una votación abierta por caso.
    with pytest.raises(NoEditable):
        _mandar(caso_id)


def test_votar_por_telegram_y_cerrar(bot):
    caso_id = _caso_aprobado(bot)
    pid, _ = _mandar(caso_id, paga="unidades", unidades=["R4520-3A", "R4520-4B"])
    (r,) = bot(f"Apruebo el presupuesto {pid}")
    assert r.texto == textos.VOTO_REGISTRADO_SI.format(unidad="4°B", n=pid)
    (r,) = bot(f"No apruebo el presupuesto {pid}")  # cambia de idea: vale el último
    assert r.texto.startswith("Listo, registré que tu unidad (4°B) no aprueba")
    (r,) = bot(f"Apruebo el presupuesto {pid}")
    resultado = pres.resultado(get_conn(), pid)
    assert (resultado.votaron, resultado.a_favor, resultado.pct_unidades) == (1, 1, Decimal("50.0"))
    assert not resultado.alcanzada  # la mitad justa no es mayoría absoluta
    # Una unidad que no paga no vota.
    (r,) = bot(f"Apruebo el presupuesto {pid}", usuario="u-1a", telefono="+5491100000101")
    assert r.texto == textos.VOTO_AJENO.format(n=pid)
    (r,) = bot(f"Apruebo el presupuesto {pid}", usuario="u-3a", telefono=TEL_3A)
    resultado = pres.resultado(get_conn(), pid)
    assert resultado.alcanzada and resultado.pct_unidades == Decimal("100.0")
    estado, cobro = panel_pres.cerrar_votacion(sesion_demo(), caso_id, pid)
    assert estado == "aprobado" and cobro == pres.Cobro(unidades=2)
    (r,) = bot(f"No apruebo el presupuesto {pid}")
    assert r.texto == textos.VOTO_CERRADO.format(n=pid)
    avisos = get_conn().execute("SELECT mensaje_json FROM outbox WHERE clave LIKE ?",
                                (f"caso:{caso_id}:presupuesto:{pid}:cierre:%",)).fetchall()
    assert avisos and "se aprobó" in json.loads(avisos[0]["mensaje_json"])["texto"]
    # Con la votación cerrada se puede mandar otro.
    _mandar(caso_id)


def test_cerrar_sin_mayoria_queda_rechazado(bot):
    caso_id = _caso_aprobado(bot)
    pid, _ = _mandar(caso_id)
    bot(f"Apruebo el presupuesto {pid}")  # 1 de 12 unidades
    assert panel_pres.cerrar_votacion(sesion_demo(), caso_id, pid) == ("rechazado", None)
    # Un rechazado no se cobra.
    with pytest.raises(DatoInvalido, match="aprobado"):
        panel_pres.cobrar(sesion_demo(), caso_id, pid)
    assert exp.borrador(get_conn(), "R4520") is None


def test_presupuesto_de_otro_caso_no_se_ve(bot):
    caso_id = _caso_aprobado(bot)
    pid, _ = _mandar(caso_id)
    with pytest.raises(servicio.NoEncontrado):
        panel_pres.archivo(sesion_demo(), caso_id + 99, pid)
    nombre, contenido, mime = panel_pres.archivo(sesion_demo(), caso_id, pid)
    assert (nombre, contenido, mime) == ("presupuesto.pdf", PDF, "application/pdf")


def test_el_intake_por_reglas_marca_proveedor(db_path):
    from eliseo.schemas import Identidad

    estado = {"mensaje": MensajeEntrante(chat_id="c", usuario_canal_id="u",
                                         texto="se me rompió el calefón, ¿a quién llamo?"),
              "identidad": Identidad(telefono=TEL_4B, unidad_id="R4520-4B", unidad="4°B", consorcio_id="R4520",
                                     nombre="Sofía")}
    r = stubs.intake(estado)["intake"]
    assert r.intent is Intent.PROVEEDOR and r.proveedor.rubro == "Gas"


def test_el_plan_del_grafo_usa_los_proveedores_cargados(bot):
    _proveedor(rubro="Plomería", nombre="Plomería Rossi", telefono="11 4555-1234")
    bot("Hay humedad en el techo del baño")
    bot("gotea desde hace una semana")
    bot(adjuntos=[Adjunto(tipo="foto", file_id="f1")])
    (caso_id,) = get_conn().execute("SELECT MAX(caso_id) FROM casos").fetchone()
    textos_plan = [f["texto"] for f in get_conn().execute("SELECT texto FROM pasos_caso WHERE caso_id = ?", (caso_id,))]
    assert any("Plomería Rossi (11 4555-1234)" in t for t in textos_plan)


def test_reclamo_y_proveedor_no_van_juntos():
    """Si el LLM marca las dos cosas ("humedad en el palier, ¿a quién llamo?"), queda el reclamo."""
    from eliseo.schemas import PedidoProveedor, ResultadoIntake

    r = ResultadoIntake(intent=Intent.PROVEEDOR, multi=[Intent.RECLAMO], reclamo=ReclamoBorrador(descripcion="x"),
                        proveedor=PedidoProveedor(rubro="Plomería"))
    assert r.intents() == [Intent.RECLAMO] and r.proveedor is None


# ---------------------------------------------------------------- cobro en las expensas (expensas-correcciones)

def _aprobar(bot, caso_id, pid, telefonos):
    for i, tel in enumerate(telefonos):
        bot(f"Apruebo el presupuesto {pid}", usuario=f"u-{i}", telefono=tel)
    return panel_pres.cerrar_votacion(sesion_demo(), caso_id, pid)


def test_aprobado_que_pagan_algunas_unidades_se_carga_en_sus_cuentas(bot):
    """Cada unidad que paga recibe al debe la misma parte que le llegó en el mensaje de la votación."""
    caso_id = _caso_aprobado(bot)
    pid, _ = _mandar(caso_id, paga="unidades", unidades=["R4520-3A", "R4520-4B"], monto="100.000,01")
    partes = {v["unidad_id"]: v["parte"] for v in pres.votantes(get_conn(), pid)}
    estado, cobro = _aprobar(bot, caso_id, pid, [TEL_3A, "+5491100000402"])
    assert estado == "aprobado" and cobro.unidades == 2
    filas = get_conn().execute("SELECT unidad_id, debe, tipo, concepto FROM movimientos_cc WHERE comprobante = ?"
                               " ORDER BY unidad_id", (f"PRES-{pid}",)).fetchall()
    assert {f["unidad_id"]: Decimal(f["debe"]) for f in filas} == partes
    assert sum(partes.values()) == Decimal("100000.01")
    assert {f["tipo"] for f in filas} == {"presupuesto"}
    assert filas[0]["concepto"] == f"Presupuesto {pid}: Cambio de la montante"
    # Una sola vez: no se cobra de nuevo.
    with pytest.raises(DatoInvalido, match="ya está en las expensas"):
        panel_pres.cobrar(sesion_demo(), caso_id, pid)


def test_aprobado_que_paga_el_consorcio_entra_al_borrador(bot):
    """Lo paga todo el consorcio: es un gasto de Reparaciones con la factura del proveedor en la
    liquidación en preparación (se abre si no hay). Si se saca del borrador, se puede sumar de nuevo."""
    caso_id = _caso_aprobado(bot)
    pid, _ = _mandar(caso_id)
    conn = get_conn()
    telefonos = [f["telefono"] for f in conn.execute(
        "SELECT MIN(v.telefono) AS telefono FROM vecinos v JOIN unidades u USING (unidad_id)"
        " WHERE u.consorcio_id = 'R4520' GROUP BY v.unidad_id ORDER BY 1").fetchall()][:7]
    estado, cobro = _aprobar(bot, caso_id, pid, telefonos)
    assert estado == "aprobado" and cobro == pres.Cobro(periodo="2026-11")
    b = exp.borrador(conn, "R4520")
    (linea,) = [l for l in b["lineas"] if l["presupuesto_id"] == pid]
    assert (linea["rubro"], linea["monto"], linea["proveedor"]) == ("Reparaciones", Decimal("120000.00"), "Plomería Rossi")
    assert linea["presupuesto_caso"] == caso_id
    assert pres.obtener(conn, pid)["comprobante"] == linea["comprobante"]
    vista = panel_pres.vista(sesion_demo(), caso_id)
    assert [d["periodo_cobro"] for d in vista["presupuestos"]] == ["2026-11"]
    # Sacarlo del borrador lo deja sin cobrar; el botón lo vuelve a sumar.
    exp.quitar_gasto(conn, "R4520", linea["id"])
    assert pres.obtener(conn, pid)["comprobante"] is None
    assert panel_pres.cobrar(sesion_demo(), caso_id, pid) == pres.Cobro(periodo="2026-11")
