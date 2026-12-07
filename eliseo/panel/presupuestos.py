"""Presupuestos de un caso desde el panel (change proveedores-y-presupuestos).

Como `seguimiento.py`: independiente de la interfaz, con la `Sesion` primero, solo para el caso
principal en curso y limitado a la administración de la sesión. Los votos, los porcentajes y la mayoría
están en `eliseo.presupuestos` (y los números en `eliseo.motor`).

    crear(...)            sube el presupuesto y lo manda a votar a los vecinos de las unidades que pagan
    cerrar_votacion(...)  cierra la votación (aprobado o rechazado según la mayoría), avisa el resultado
                          y, si se aprobó, lo pasa a las expensas (eliseo.presupuestos.cobrar)
    cobrar(...)           pasa a las expensas un aprobado que quedó sin cobrar
    archivo(...)          el archivo subido, para descargarlo
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from eliseo import archivos, expensas, textos
from eliseo import presupuestos as pres
from eliseo.cuentas import Sesion
from eliseo.formato import pesos
from eliseo.panel.padron import DatoInvalido
from eliseo.panel.seguimiento import NoEditable, _caso_en_curso, _lote
from eliseo.panel.servicio import NoEncontrado, _caso_de, _conn
from eliseo.plataforma import escritura, lectura
from eliseo.plataforma import seguimiento as historial
from eliseo.schemas import MensajeSaliente

log = logging.getLogger(__name__)

MAX_BYTES = 10 * 1024 * 1024
MAX_TEXTO = 300
TIPOS = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff"}

__all__ = ["DatoInvalido", "NoEditable", "NoEncontrado", "crear", "cerrar_votacion", "cobrar", "archivo", "monto"]

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")


def _hoy() -> date:
    return datetime.now(ZONA).date()


def monto(texto: str) -> Decimal:
    """"150.000", "150000,50", "$ 1.234.567,89" → Decimal. DatoInvalido si no es un monto positivo."""
    t = re.sub(r"[\s$]", "", texto or "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1 or re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        valor = Decimal(t)
    except InvalidOperation:
        raise DatoInvalido("Escribí el monto en pesos, por ejemplo 150.000 o 150.000,50.") from None
    if valor <= 0 or valor != valor.quantize(Decimal("0.01")):
        raise DatoInvalido("Escribí el monto en pesos, por ejemplo 150.000 o 150.000,50.")
    return valor


def tipo_archivo(contenido: bytes) -> str:
    for mime, firma in TIPOS.items():
        if contenido.startswith(firma):
            return mime
    raise DatoInvalido("El presupuesto tiene que ser un PDF o una foto (JPG o PNG).")


def _texto(texto: str, campo: str) -> str:
    t = " ".join((texto or "").split())
    if not t:
        raise DatoInvalido(f"Escribí {campo}.")
    return t[:MAX_TEXTO]


def unidades_que_pagan(conn, consorcio_id: str, paga: str, elegidas: list[str] | None) -> dict[str, Decimal]:
    todas = {u["unidad_id"]: u["coeficiente"] for u in lectura.unidades(conn, consorcio_id)}
    if paga == "consorcio":
        return todas
    if paga != "unidades":
        raise DatoInvalido("Elegí quién lo paga.")
    pedidas = {u for u in (elegidas or []) if u}
    if not pedidas:
        raise DatoInvalido("Elegí al menos una unidad que lo paga.")
    if pedidas - set(todas):
        raise NoEncontrado("No es una unidad de este edificio")
    return {u: c for u, c in todas.items() if u in pedidas}


def mensaje_votacion(p: dict, unidad: str, parte: Decimal) -> str:
    return (f"Presupuesto {p['id']} para votar: {p['descripcion']}.\n"
            f"Proveedor: {p['proveedor']}. Total: {pesos(Decimal(p['monto']))}.\n"
            f"A tu unidad ({unidad}) le toca {pesos(parte)}.\n\n"
            "¿Lo aprobás? Tocá uno de los botones. Cada unidad tiene un voto: si votan varios de la misma "
            "unidad, vale el último.")


def _vecinos(conn, unidad_ids: list[str]) -> list[dict]:
    if not unidad_ids:
        return []
    marcas = ", ".join("?" for _ in unidad_ids)
    return [dict(f) for f in conn.execute(
        f"SELECT v.telefono, v.nombre, v.unidad_id, u.unidad FROM vecinos v JOIN unidades u ON u.unidad_id = v.unidad_id"
        f" WHERE v.unidad_id IN ({marcas}) ORDER BY u.piso, u.depto, v.nombre", unidad_ids).fetchall()]


def crear(sesion: Sesion, caso_id: int, *, proveedor: str, descripcion: str, monto_texto: str, archivo_nombre: str,
          contenido: bytes, paga: str, unidades: list[str] | None = None, lote: str | None = None,
          conn=None) -> tuple[int, int]:
    """Sube el presupuesto y lo manda a votar. Devuelve (id del presupuesto, mensajes encolados).
    Un caso tiene una sola votación abierta a la vez. Repetir el mismo `lote` no crea otro."""
    conn = _conn(conn)
    caso = _caso_en_curso(conn, sesion, caso_id)
    abiertas = [p for p in pres.del_caso(conn, caso_id) if p["estado"] == "abierta"]
    proveedor = _texto(proveedor, "el proveedor")
    descripcion = _texto(descripcion, "qué se arregla")
    valor = monto(monto_texto)
    if not contenido:
        raise DatoInvalido("Subí el archivo del presupuesto.")
    if len(contenido) > MAX_BYTES:
        raise DatoInvalido("El archivo pesa más de 10 MB.")
    mime = tipo_archivo(contenido)
    pagan = unidades_que_pagan(conn, caso.consorcio_id, paga, unidades)
    clave = f"caso:{caso_id}:presupuesto:{_lote(lote)}"
    repetido = next((p for p in abiertas if p["clave"] == clave), None)
    if repetido is not None:  # doble clic: ya se creó y se mandó
        return repetido["id"], 0
    if abiertas:
        raise NoEditable("Ya hay un presupuesto en votación: cerrá esa votación antes de mandar otro.")
    ruta = archivos.guardar_presupuesto(caso.consorcio_id, caso_id, archivo_nombre or "presupuesto", contenido, mime)
    pid, nuevo = pres.crear(conn, caso_id=caso_id, consorcio_id=caso.consorcio_id, proveedor=proveedor,
                            descripcion=descripcion, monto=valor, archivo_nombre=archivo_nombre or "presupuesto",
                            archivo_path=ruta, paga=paga, unidades=pagan, autor=sesion.email, clave=clave)
    if not nuevo:
        return pid, 0
    p = pres.obtener(conn, pid)
    partes = pres.partes_del_monto(valor, pagan)
    destinatarios = []
    for v in _vecinos(conn, list(pagan)):
        clave_msg = f"{clave}:{v['telefono']}"
        escritura.encolar_mensaje(conn, f"vecino:{v['telefono']}", MensajeSaliente(
            texto=mensaje_votacion(p, v["unidad"], partes[v["unidad_id"]]), de_la_administracion=True,
            botones=[textos.BOTON_APRUEBO.format(n=pid), textos.BOTON_NO_APRUEBO.format(n=pid)],
            documento=ruta, documento_nombre=p["archivo_nombre"]), clave=clave_msg)
        destinatarios.append({"nombre": v["nombre"], "unidad": v["unidad"], "telefono": v["telefono"],
                              "caso_id": None, "clave": clave_msg})
    historial.registrar(conn, caso_id, "mensaje", sesion.email,
                        f"Presupuesto {pid} enviado a votar: {descripcion} ({proveedor}, {pesos(valor)}).",
                        destinatarios, clave=clave)
    log.info("Caso %s: presupuesto %s a votación de %d unidades", caso_id, pid, len(pagan))
    return pid, len(destinatarios)


def _presupuesto_del_caso(conn, sesion: Sesion, caso_id: int, presupuesto_id: int) -> dict:
    _caso_de(conn, sesion, caso_id)
    p = pres.obtener(conn, presupuesto_id)
    if p is None or p["caso_id"] != caso_id:
        raise NoEncontrado(presupuesto_id)
    return p


def cerrar_votacion(sesion: Sesion, caso_id: int, presupuesto_id: int, lote: str | None = None,
                    conn=None) -> tuple[str, pres.Cobro | None]:
    """Cierra la votación y les avisa el resultado a los vecinos que la recibieron. Si se aprobó, lo pasa a
    las expensas. Devuelve (estado, dónde se cobró o None)."""
    conn = _conn(conn)
    _caso_en_curso(conn, sesion, caso_id)
    p = _presupuesto_del_caso(conn, sesion, caso_id, presupuesto_id)
    if p["estado"] != "abierta":
        return p["estado"], None
    estado = pres.cerrar(conn, presupuesto_id, sesion.email)
    cobro = None
    if estado == "aprobado":
        try:
            cobro = pres.cobrar(conn, presupuesto_id, _hoy())
        except expensas.ErrorExpensas:
            # Queda aprobado y sin cobrar: la página del caso ofrece sumarlo a mano.
            log.warning("No se pudo pasar el presupuesto %s a las expensas", presupuesto_id, exc_info=True)
    r = pres.resultado(conn, presupuesto_id)
    texto = (f"La votación del presupuesto {presupuesto_id} ({p['descripcion']}) cerró: "
             f"{'se aprobó' if estado == 'aprobado' else 'no se aprobó'}. Votó a favor el {r.pct_unidades}% de las "
             f"unidades, que suman el {r.pct_coeficientes}% del coeficiente.")
    clave = f"caso:{caso_id}:presupuesto:{presupuesto_id}:cierre"
    destinatarios = []
    for v in _vecinos(conn, [f["unidad_id"] for f in pres.votantes(conn, presupuesto_id)]):
        clave_msg = f"{clave}:{v['telefono']}"
        escritura.encolar_mensaje(conn, f"vecino:{v['telefono']}",
                                  MensajeSaliente(texto=texto, de_la_administracion=True), clave=clave_msg)
        destinatarios.append({"nombre": v["nombre"], "unidad": v["unidad"], "telefono": v["telefono"],
                              "caso_id": None, "clave": clave_msg})
    historial.registrar(conn, caso_id, "mensaje", sesion.email, texto, destinatarios, clave=clave)
    return estado, cobro


def cobrar(sesion: Sesion, caso_id: int, presupuesto_id: int, conn=None) -> pres.Cobro:
    """Pasa a las expensas un presupuesto aprobado que quedó sin cobrar (p. ej. si se sacó el gasto del
    borrador). Vale también con el caso ya cerrado."""
    conn = _conn(conn)
    _presupuesto_del_caso(conn, sesion, caso_id, presupuesto_id)
    try:
        return pres.cobrar(conn, presupuesto_id, _hoy())
    except expensas.ErrorExpensas as e:
        raise DatoInvalido(str(e)) from None


def archivo(sesion: Sesion, caso_id: int, presupuesto_id: int, conn=None) -> tuple[str, bytes, str]:
    conn = _conn(conn)
    p = _presupuesto_del_caso(conn, sesion, caso_id, presupuesto_id)
    contenido = archivos.leer(p["archivo_path"])
    return p["archivo_nombre"], contenido, tipo_archivo(contenido)


def vista(sesion: Sesion, caso_id: int, conn=None) -> dict:
    """Lo que muestra la página del caso: cada presupuesto con su resultado y sus votantes, y las
    unidades del edificio (para elegir cuáles pagan)."""
    conn = _conn(conn)
    caso = _caso_de(conn, sesion, caso_id)
    return {
        "presupuestos": [{"p": p, "resultado": pres.resultado(conn, p["id"]), "votantes": pres.votantes(conn, p["id"]),
                          "periodo_cobro": _periodo_cobro(conn, p)}
                         for p in pres.del_caso(conn, caso_id)],
        "unidades": lectura.unidades(conn, caso.consorcio_id),
    }


def _periodo_cobro(conn, p: dict) -> str | None:
    """El período de la liquidación en que entró como gasto (si lo paga el consorcio y ya se cobró)."""
    if p["paga"] != "consorcio" or not p.get("comprobante"):
        return None
    f = conn.execute("SELECT periodo FROM facturas WHERE fac_id = ?", (p["comprobante"],)).fetchone()
    return f["periodo"] if f else None
