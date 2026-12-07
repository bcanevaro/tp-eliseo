"""Lógica del panel del administrador (spec panel-admin).

La capa web (`eliseo/web/`) solo dibuja lo que devuelve este módulo, así que todo lo que importa
(qué ve el administrador, qué se manda y a quién) se testea acá.

El panel es el único approval boundary: es el único lugar del sistema que retoma un caso
con una `DecisionAdmin`.

Aislamiento por administración (spec cuentas-admin, design D5): toda función recibe la `Sesion`
y filtra por su administración dentro de la consulta. Un caso, una derivación o un consorcio de
otra administración se trata como inexistente (`NoEncontrado`), sin distinguir "no existe" de
"no es tuyo".
"""
import json
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from eliseo import atencion, documentos
from eliseo.corpus import cargar_corpus
from eliseo.cuentas import Sesion
from eliseo.ejecucion import adherentes, con_numero_de_caso, mensaje_aprobado, tipo_pedido
from eliseo.grafo import runtime
from eliseo.plataforma import escritura, grupos as grupos_db, lectura
from eliseo.plataforma.db import Conexion, get_conn
from eliseo.schemas import AccionAdmin, Caso, DecisionAdmin, Dictamen, EstadoCaso, MensajeSaliente, tipo_de_referencia

# Orden de la bandeja: las urgencias siempre primero.
GRUPOS = [
    ("urgencias", "🚨 Urgencias"),
    ("pendientes", "📝 Dictámenes pendientes de aprobación"),
    ("sin_fuente", "❓ Consultas sin fuente"),
    ("hablar", "🙋 Piden hablar con una persona"),
    ("incompletos", "⏳ Reclamos incompletos"),
]
_TIPOS_HABLAR = ("hablar_con_admin", "no_entendido")
_NOMBRE_PEDIDO = {"inspeccion": "inspección", "trabajo": "trabajo"}


@dataclass
class Item:
    tipo: str  # "caso" o "derivacion"
    id: int
    titulo: str
    detalle: str
    creado: str
    unidad_id: str | None = None  # la unidad del caso o de la derivación (spec panel-web §7.4)
    vecinos: int = 1  # cuántos reportes tiene su grupo (spec agrupamiento)
    unidades: list[str] = field(default_factory=list)  # las unidades que lo reportaron, si es un grupo
    nuevos: int = 0  # pedido de hablar: mensajes del vecino que la administración no vio (eliseo/atencion.py)
    en_conversacion: bool = False  # pedido de hablar que la administración está atendiendo


@dataclass
class DetalleCaso:
    caso: Caso
    vecino: dict
    dictamen: Dictamen | None
    dictamen_id: int | None
    version: int | None
    verificacion: dict | None
    fuentes: dict[str, str]  # ref → texto de la fuente, para mostrar al lado de cada cita
    decisiones: list[dict] = field(default_factory=list)
    pedidos: list[dict] = field(default_factory=list)
    precedente: dict | None = None
    esperando_decision: bool = False
    grupo: list[dict] = field(default_factory=list)  # los reportes del grupo, el principal primero


@dataclass
class VistaPrevia:
    """Lo que la confirmación muestra antes de ejecutar: exactamente qué sale y a quién."""
    destinatario: str
    canal_vinculado: bool
    mensaje: str | None
    pedido: str | None
    de_la_administracion: bool
    # Con un grupo, todos los vecinos que reciben el mensaje: {nombre, unidad, vinculado}.
    destinatarios: list[dict] = field(default_factory=list)


class NoEncontrado(KeyError):
    """No existe, o es de otra administración (para el panel es lo mismo)."""


def _conn(conn: Conexion | None) -> Conexion:
    return conn or get_conn()


# Consorcios ya verificados como (administracion_id, consorcio_id) activos durante el pedido en curso.
# Una página llama a varias funciones de este módulo y cada una valida el consorcio: con la base lejos
# (Supabase), repetir esa consulta cuesta un viaje cada vez. Solo vive dentro de `recordar_permisos()`
# (un pedido del panel); fuera de él, cada validación va a la base como siempre.
_verificados: ContextVar[set[tuple[str, str]] | None] = ContextVar("consorcios_verificados", default=None)


@contextmanager
def recordar_permisos():
    token = _verificados.set(set())
    try:
        yield
    finally:
        _verificados.reset(token)


def olvidar_consorcio(consorcio_id: str) -> None:
    """Después de dar de baja un consorcio, que el resto del pedido lo vuelva a validar."""
    verificados = _verificados.get()
    if verificados is not None:
        for clave in [c for c in verificados if c[1] == consorcio_id]:
            verificados.discard(clave)


def consorcios(sesion: Sesion, conn=None) -> list[dict]:
    """Los consorcios activos de la administración de la sesión."""
    filas = [dict(f) for f in _conn(conn).execute(
        "SELECT consorcio_id, nombre FROM consorcios WHERE administracion_id = ? AND activo = 1 ORDER BY nombre",
        (sesion.administracion_id,))]
    verificados = _verificados.get()
    if verificados is not None:
        verificados.update((sesion.administracion_id, f["consorcio_id"]) for f in filas)
    return filas


def _consorcio_de(conn, sesion: Sesion, consorcio_id: str | None) -> str:
    """El mismo consorcio_id si es de la sesión y está activo; si no, NoEncontrado."""
    verificados = _verificados.get()
    if consorcio_id and verificados is not None and (sesion.administracion_id, consorcio_id) in verificados:
        return consorcio_id
    ok = consorcio_id and conn.execute(
        "SELECT 1 FROM consorcios WHERE consorcio_id = ? AND administracion_id = ? AND activo = 1",
        (consorcio_id, sesion.administracion_id)).fetchone()
    if not ok:
        raise NoEncontrado(f"No existe el consorcio {consorcio_id}")
    if verificados is not None:
        verificados.add((sesion.administracion_id, consorcio_id))
    return consorcio_id


def _caso_de(conn, sesion: Sesion, caso_id: int) -> Caso:
    caso = escritura.obtener_caso(conn, caso_id)
    if caso is None:
        raise NoEncontrado(f"No existe el caso {caso_id}")
    try:
        _consorcio_de(conn, sesion, caso.consorcio_id)
    except NoEncontrado:
        raise NoEncontrado(f"No existe el caso {caso_id}") from None
    return caso


def _derivacion_de(conn, sesion: Sesion, derivacion_id: int):
    d = conn.execute("SELECT * FROM derivaciones WHERE id = ?", (derivacion_id,)).fetchone()
    try:
        _consorcio_de(conn, sesion, d["consorcio_id"] if d else None)
    except NoEncontrado:
        raise NoEncontrado(f"No existe la derivación {derivacion_id}") from None
    return d


def vecinos(sesion: Sesion, consorcio_id: str, conn=None) -> list[dict]:
    """Vecinos de un consorcio de la sesión (para el simulador y el padrón)."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    return [dict(f) for f in conn.execute(
        """SELECT v.telefono, v.nombre, u.unidad, u.unidad_id FROM vecinos v JOIN unidades u USING (unidad_id)
           WHERE u.consorcio_id = ? ORDER BY u.piso, u.depto""", (consorcio_id,))]


def _vecino(conn, unidad_id: str | None, telefono: str | None = None) -> dict:
    sql = """SELECT v.nombre, v.telefono, u.unidad FROM vecinos v JOIN unidades u USING (unidad_id)
             WHERE {} LIMIT 1"""
    fila = (conn.execute(sql.format("v.telefono = ?"), (telefono,)).fetchone() if telefono else None) or \
           (conn.execute(sql.format("v.unidad_id = ?"), (unidad_id,)).fetchone() if unidad_id else None)
    return dict(fila) if fila else {"nombre": "?", "telefono": telefono, "unidad": unidad_id or "?"}


def bandeja(sesion: Sesion, consorcio_id: str, conn=None) -> dict[str, list[Item]]:
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    grupos: dict[str, list[Item]] = {g: [] for g, _ in GRUPOS}

    # Los vecinos del consorcio en una sola consulta, en vez de una por fila; quien no esté acá
    # (p. ej. un teléfono de otro consorcio) se busca como antes con `_vecino`.
    por_telefono: dict[str, dict] = {}
    por_unidad: dict[str, dict] = {}
    for f in conn.execute(
            """SELECT v.nombre, v.telefono, u.unidad, u.unidad_id FROM vecinos v JOIN unidades u USING (unidad_id)
               WHERE u.consorcio_id = ? ORDER BY v.telefono""", (consorcio_id,)):
        v = {"nombre": f["nombre"], "telefono": f["telefono"], "unidad": f["unidad"]}
        por_telefono.setdefault(f["telefono"], v)
        por_unidad.setdefault(f["unidad_id"], v)

    def vecino_de(unidad_id: str | None, telefono: str | None = None) -> dict:
        encontrado = por_telefono.get(telefono) if telefono else por_unidad.get(unidad_id)
        return encontrado or _vecino(conn, unidad_id, telefono)

    derivaciones = conn.execute(
        "SELECT * FROM derivaciones WHERE consorcio_id = ? AND estado = 'pendiente' ORDER BY creado DESC, id DESC",
        (consorcio_id,)).fetchall()
    sin_leer = atencion.no_leidos(conn, [d["id"] for d in derivaciones if d["tipo"] == "hablar_con_admin"])
    # Una fila por grupo (spec panel-admin, "Bandeja por grupo"): el principal es la derivación más
    # antigua pendiente; la fila lleva la fecha del último reporte y las unidades de todos.
    por_grupo: dict[int, list] = {}
    for d in derivaciones:
        if d["grupo_id"] is not None:
            por_grupo.setdefault(d["grupo_id"], []).append(d)
    for d in derivaciones:
        grupo = {"urgencia": "urgencias", "sin_fuente": "sin_fuente"}.get(
            d["tipo"], "hablar" if d["tipo"] in _TIPOS_HABLAR else None)
        if not grupo:
            continue
        juntas = por_grupo.get(d["grupo_id"], [d]) if d["grupo_id"] is not None else [d]
        principal = min(juntas, key=lambda x: (x["creado"], x["id"]))
        if principal["id"] != d["id"]:
            continue
        v = vecino_de(d["unidad_id"], d["telefono"])
        if len(juntas) == 1:
            titulo = f"{v['unidad']} · {v['nombre']}"
            unidades = []
        else:
            unidades = _unidades([vecino_de(x["unidad_id"], x["telefono"])["unidad"]
                                  for x in sorted(juntas, key=lambda x: (x["creado"], x["id"]))])
            titulo = f"{len(juntas)} vecinos · {', '.join(unidades)}"
        item = Item("derivacion", d["id"], titulo, d["texto"], max(x["creado"] for x in juntas),
                    d["unidad_id"], vecinos=len(juntas), unidades=unidades)
        if d["tipo"] == "hablar_con_admin":
            item.en_conversacion = atencion.atendida(conn, d["id"])
            if nuevo := sin_leer.get(d["id"]):
                # El último mensaje del vecino y su hora: la fila sube y muestra lo que escribió.
                item.nuevos, item.detalle, item.creado = nuevo["cantidad"], nuevo["ultimo"], _iso(nuevo["creado"])
        grupos[grupo].append(item)

    # Los pedidos con mensajes nuevos del vecino, primero (el más reciente arriba).
    grupos["hablar"].sort(key=lambda i: (i.nuevos > 0, _iso(i.creado) if i.nuevos else ""), reverse=True)

    casos = conn.execute(
        "SELECT * FROM casos WHERE consorcio_id = ? AND estado IN (?, ?) ORDER BY actualizado DESC",
        (consorcio_id, EstadoCaso.PENDIENTE_APROBACION.value, EstadoCaso.INCOMPLETO.value)).fetchall()
    for c in casos:
        caso = escritura.obtener_caso(conn, c["caso_id"])
        v = vecino_de(caso.unidad_id)
        grupo = "pendientes" if caso.estado is EstadoCaso.PENDIENTE_APROBACION else "incompletos"
        titulo, creado, n, unidades = f"Caso #{caso.caso_id} · {v['unidad']} · {v['nombre']}", c["actualizado"], 1, []
        if caso.grupo_id is not None:
            miembros = grupos_db.miembros(conn, caso.grupo_id)
            if len(miembros) > 1:
                n = len(miembros)
                unidades = _unidades([vecino_de(escritura.obtener_caso(conn, m["ref_id"]).unidad_id, m["telefono"])["unidad"]
                                      for m in miembros if m["ref_tipo"] == "caso"])
                titulo = f"Caso #{caso.caso_id} · {n} vecinos · {', '.join(unidades)}"
                creado = max(creado, *(_iso(m["creado"]) for m in miembros))
        grupos[grupo].append(Item("caso", caso.caso_id, titulo, caso.reclamo.descripcion, creado, caso.unidad_id,
                                  vecinos=n, unidades=unidades))
    # Un grupo que recibe un reporte nuevo sube al tope de su sección.
    for items in grupos.values():
        items.sort(key=lambda i: _iso(i.creado), reverse=True)
    return grupos


def _unidades(etiquetas: list[str]) -> list[str]:
    """Sin repetir, en el orden en que reportaron (un vecino que repite su reporte cuenta una vez)."""
    return list(dict.fromkeys(etiquetas))


def _iso(fecha: str) -> str:
    """'2026-12-05 10:00:00' y '2026-12-05T10:00:00+00:00' comparables como texto."""
    return str(fecha).replace("T", " ")[:19]


def historial(sesion: Sesion, consorcio_id: str, conn=None, limite: int = 20) -> list[dict]:
    """Casos ya decididos o en análisis, para consulta."""
    conn = _conn(conn)
    _consorcio_de(conn, sesion, consorcio_id)
    filas = conn.execute(
        """SELECT caso_id, unidad_id, estado, actualizado FROM casos
           WHERE consorcio_id = ? AND estado NOT IN (?, ?) ORDER BY actualizado DESC LIMIT ?""",
        (consorcio_id, EstadoCaso.PENDIENTE_APROBACION.value, EstadoCaso.INCOMPLETO.value, limite)).fetchall()
    return [dict(f) for f in filas]


def _texto_fuente(conn, consorcio_id: str, ref: str) -> str:
    tipo = tipo_de_referencia(ref)
    if tipo in ("Reglamento", "Acta", "Otro"):
        # Si ya no está vigente (acta dada de baja, reglamento reemplazado), el texto que se citó.
        doc = cargar_corpus(consorcio_id).get(ref) or documentos.texto_historico(conn, consorcio_id, ref)
        return f"{doc.titulo}. {doc.texto}" if doc else "(no existe en el corpus)"
    if tipo == "Precedente":
        p = next((p for p in lectura.precedentes(conn, consorcio_id) if p["prec_id"] == ref), None)
        return f"{p['descripcion']} Resolución: {p['resolucion']} ({p['fecha']})" if p else "(no existe)"
    if tipo == "Factura":
        f = lectura.factura(conn, consorcio_id, ref)
        return f"{f['proveedor']} · {f['concepto']} · $ {f['monto']} · {f['fecha']}" if f else "(no existe)"
    return ""


def detalle_caso(sesion: Sesion, caso_id: int, conn=None) -> DetalleCaso:
    conn = _conn(conn)
    caso = _caso_de(conn, sesion, caso_id)
    fila = conn.execute(
        "SELECT * FROM dictamenes WHERE caso_id = ? ORDER BY version DESC LIMIT 1", (caso_id,)).fetchone()
    dictamen = Dictamen.model_validate_json(fila["dictamen_json"]) if fila else None
    verificacion = json.loads(fila["verificacion_json"]) if fila and fila["verificacion_json"] else None
    fuentes = {ref: _texto_fuente(conn, caso.consorcio_id, ref)
               for ref in sorted(dictamen.todas_las_citas())} if dictamen else {}
    decisiones = [dict(d) for d in conn.execute(
        "SELECT accion, admin_id, mensaje_final, motivo, creado FROM decisiones WHERE caso_id = ? ORDER BY id",
        (caso_id,))]
    pedidos = [dict(p) for p in conn.execute(
        "SELECT tipo, descripcion, creado FROM pedidos WHERE caso_id = ? ORDER BY id", (caso_id,))]
    prec = conn.execute("SELECT prec_id, resolucion FROM precedentes WHERE caso_id = ?", (caso_id,)).fetchone()
    try:
        esperando = "panel" in runtime.estado_caso(caso_id)["siguiente"]
    except Exception:  # sin checkpoint (p. ej. base recién sembrada)
        esperando = False
    return DetalleCaso(
        caso=caso, vecino=_vecino(conn, caso.unidad_id), dictamen=dictamen,
        dictamen_id=fila["dictamen_id"] if fila else None, version=fila["version"] if fila else None,
        verificacion=verificacion, fuentes=fuentes, decisiones=decisiones, pedidos=pedidos,
        precedente=dict(prec) if prec else None, esperando_decision=esperando,
        grupo=_reportes_del_grupo(conn, caso.grupo_id))


def _reportes_del_grupo(conn, grupo_id: int | None) -> list[dict]:
    """Cada reporte del grupo con su vecino, texto, fotos y quién lo agrupó (spec panel-admin,
    "Detalle del grupo"). Vacío si no hay grupo o si el grupo tiene un solo reporte."""
    if grupo_id is None:
        return []
    miembros = grupos_db.miembros(conn, grupo_id)
    if len(miembros) < 2:
        return []
    salida = []
    for n, m in enumerate(miembros):
        if m["ref_tipo"] == "caso":
            c = escritura.obtener_caso(conn, m["ref_id"])
            v = _vecino(conn, c.unidad_id, m["telefono"])
            texto, estado, fotos = c.reclamo.descripcion, c.estado.value, len(c.reclamo.fotos)
        else:
            d = conn.execute("SELECT * FROM derivaciones WHERE id = ?", (m["ref_id"],)).fetchone()
            v = _vecino(conn, d["unidad_id"], d["telefono"])
            texto, estado, fotos = d["texto"], d["estado"], 0
        salida.append({"ref_tipo": m["ref_tipo"], "ref_id": m["ref_id"], "principal": n == 0,
                       "nombre": v["nombre"], "unidad": v["unidad"], "texto": texto, "estado": estado,
                       "fotos": fotos, "creado": m["creado"], "por": m["por"], "confianza": m["confianza"],
                       "motivo": m["motivo"]})
    return salida


def armar_decision(accion: AccionAdmin | str, sesion: Sesion, mensaje_final: str | None = None,
                   motivo: str | None = None) -> DecisionAdmin:
    """Valida con el contrato: rechazar exige motivo y modificar exige el mensaje editado.
    El autor es la cuenta de la sesión (spec cuentas-admin, "Decisión firmada por la cuenta")."""
    accion = AccionAdmin(accion)
    return DecisionAdmin(
        accion=accion, admin_id=sesion.email,
        mensaje_final=(mensaje_final or None) if accion is not AccionAdmin.APROBAR else None,
        motivo=(motivo or None) if accion is AccionAdmin.RECHAZAR else None,
    )


def vista_previa(detalle: DetalleCaso, decision: DecisionAdmin, conn=None) -> VistaPrevia:
    conn = _conn(conn)
    v = detalle.vecino
    destinatario = f"{v['nombre']} ({v['unidad']}) por Telegram"
    vinculado = bool(v.get("telefono") and lectura.chat_de_telefono(conn, v["telefono"]))
    # Con un grupo, la confirmación lista a todos los vecinos que reciben el mensaje (spec ejecucion).
    otros = adherentes(conn, detalle.caso)
    destinatarios = ([{"nombre": v["nombre"], "unidad": v["unidad"], "vinculado": vinculado}]
                     + [_destinatario(conn, c.unidad_id, tel) for c, tel in otros]) if otros else []
    if decision.accion is AccionAdmin.RECHAZAR:
        texto = con_numero_de_caso(decision.mensaje_final, detalle.caso.caso_id) if decision.mensaje_final else None
        return VistaPrevia(destinatario, vinculado, texto, None, True, destinatarios)
    d = detalle.dictamen
    return VistaPrevia(destinatario, vinculado, mensaje_aprobado(detalle.caso, d, decision.mensaje_final),
                       f"{_NOMBRE_PEDIDO[tipo_pedido(d)]}: {d.recomendacion.accion}", False, destinatarios)


def decidir(sesion: Sesion, caso_id: int, decision: DecisionAdmin) -> Caso:
    """Retoma el grafo del caso. Un segundo intento (doble click) falla sin ejecutar nada.
    El autor queda siempre como la cuenta de la sesión, aunque la decisión diga otro."""
    _caso_de(get_conn(), sesion, caso_id)
    decision = decision.model_copy(update={"admin_id": sesion.email})
    final = runtime.retomar_caso(caso_id, decision)
    return final["caso"]


def responder_derivacion(sesion: Sesion, derivacion_id: int, texto: str, conn=None) -> bool:
    """Respuesta manual al vecino por el mismo canal, marcada como de la administración."""
    conn = _conn(conn)
    if not texto.strip():
        raise ValueError("La respuesta no puede estar vacía")
    d = _derivacion_de(conn, sesion, derivacion_id)
    if not d["telefono"]:
        raise NoEncontrado(f"La derivación {derivacion_id} no tiene teléfono")
    # Con un grupo, la misma respuesta le llega a cada vecino que lo reportó (spec panel-admin).
    encolado = False
    for m in _derivaciones_juntas(conn, d):
        if m["telefono"]:
            encolado |= escritura.encolar_mensaje(conn, f"vecino:{m['telefono']}",
                                                  MensajeSaliente(texto=texto.strip(), de_la_administracion=True),
                                                  clave=f"derivacion:{m['id']}:respuesta")
        escritura.resolver_derivacion(conn, m["id"], f"respondida por {sesion.email}")
    if d["grupo_id"] is not None:
        grupos_db.resolver(conn, d["grupo_id"])
    return encolado


def _derivaciones_juntas(conn, d) -> list:
    """La derivación y, si tiene grupo, las demás pendientes del grupo."""
    if d["grupo_id"] is None:
        return [d]
    return conn.execute("SELECT * FROM derivaciones WHERE grupo_id = ? AND estado = 'pendiente' ORDER BY creado, id",
                        (d["grupo_id"],)).fetchall() or [d]


def destinatarios_derivacion(sesion: Sesion, derivacion_id: int, conn=None) -> list[dict]:
    """A quiénes llega la respuesta manual de una derivación: {nombre, unidad, vinculado}."""
    conn = _conn(conn)
    d = _derivacion_de(conn, sesion, derivacion_id)
    return [_destinatario(conn, m["unidad_id"], m["telefono"]) for m in _derivaciones_juntas(conn, d)]


def _destinatario(conn, unidad_id: str | None, telefono: str | None) -> dict:
    v = _vecino(conn, unidad_id, telefono)
    return {"nombre": v["nombre"], "unidad": v["unidad"],
            "vinculado": bool(v.get("telefono") and lectura.chat_de_telefono(conn, v["telefono"]))}


def descartar_derivacion(sesion: Sesion, derivacion_id: int, conn=None) -> None:
    conn = _conn(conn)
    d = _derivacion_de(conn, sesion, derivacion_id)
    for m in _derivaciones_juntas(conn, d):
        escritura.resolver_derivacion(conn, m["id"], f"descartada por {sesion.email}")
    if d["grupo_id"] is not None:
        grupos_db.resolver(conn, d["grupo_id"], "descartado")


def derivacion(sesion: Sesion, derivacion_id: int, conn=None) -> dict:
    conn = _conn(conn)
    d = dict(_derivacion_de(conn, sesion, derivacion_id))
    d["vecino"] = _vecino(conn, d["unidad_id"], d["telefono"])
    d["detalle"] = json.loads(d["detalle_json"]) if d.get("detalle_json") else None
    d["grupo"] = [r for r in _reportes_del_grupo(conn, d["grupo_id"]) if r["estado"] == "pendiente"]
    if len(d["grupo"]) < 2:
        d["grupo"] = []
    d["chat"] = d["tipo"] == "hablar_con_admin" and not (d["detalle"] or {}).get("convivencia")
    d["mensajes"] = atencion.mensajes(conn, derivacion_id) if d["chat"] else []
    d["atendida"] = d["chat"] and atencion.atendida(conn, derivacion_id)
    return d


# ---------------------------------------------------------------- atención humana (eliseo/atencion.py)

def _pedido_de_hablar(conn, sesion: Sesion, derivacion_id: int) -> dict:
    d = dict(_derivacion_de(conn, sesion, derivacion_id))
    if d["tipo"] != "hablar_con_admin" or d["estado"] != "pendiente" or not d["telefono"]:
        raise NoEncontrado(f"La derivación {derivacion_id} no es una conversación abierta")
    return d


def escribir_en_conversacion(sesion: Sesion, derivacion_id: int, texto: str, conn=None) -> bool:
    """La administración le escribe al vecino desde el chat del pedido y toma la conversación."""
    conn = _conn(conn)
    return atencion.escribir(conn, _pedido_de_hablar(conn, sesion, derivacion_id), texto, sesion.email)


def terminar_conversacion(sesion: Sesion, derivacion_id: int, conn=None) -> None:
    """Cierra el pedido de hablar: el vecino recibe el aviso y vuelve a contestar el bot."""
    conn = _conn(conn)
    atencion.terminar(conn, _pedido_de_hablar(conn, sesion, derivacion_id), sesion.email)


def marcar_conversacion_leida(sesion: Sesion, derivacion_id: int, conn=None) -> None:
    conn = _conn(conn)
    _derivacion_de(conn, sesion, derivacion_id)
    atencion.marcar_leidos(conn, derivacion_id)


# ---------------------------------------------------------------- separar y agrupar (spec agrupamiento)

class NoAgrupable(ValueError):
    """La operación de agrupamiento no se puede hacer (otro tipo, ya resuelto, el principal…)."""


def _tipo_de(conn, ref_tipo: str, fila) -> str:
    if ref_tipo == "caso":
        return "reclamo"
    return fila["tipo"]


def _ref(conn, sesion: Sesion, ref_tipo: str, ref_id: int):
    """(fila o Caso, consorcio, tipo de grupo, abierto) de un caso o una derivación de la sesión."""
    if ref_tipo == "caso":
        c = _caso_de(conn, sesion, ref_id)
        abiertos = (EstadoCaso.PENDIENTE_APROBACION, EstadoCaso.AGRUPADO, EstadoCaso.REGISTRADO, EstadoCaso.EN_ANALISIS)
        return c, c.consorcio_id, "reclamo", c.estado in abiertos
    if ref_tipo == "derivacion":
        d = _derivacion_de(conn, sesion, ref_id)
        agrupable = d["tipo"] in ("urgencia", "sin_fuente")
        return d, d["consorcio_id"], d["tipo"] if agrupable else None, d["estado"] == "pendiente"
    raise NoEncontrado(ref_tipo)


def separar(sesion: Sesion, ref_tipo: str, ref_id: int, conn=None, lanzar_caso=None) -> None:
    """Saca un reporte de su grupo (spec agrupamiento, "Separar y agrupar a mano"). Un caso
    separado vuelve a su dictamen pendiente si ya lo tenía, o a REGISTRADO y se analiza (con
    `lanzar_caso(caso_id, telefono)`, por defecto `runtime.iniciar_caso`). El principal de un
    reclamo no se separa: ya tiene su análisis; se separan los demás."""
    conn = _conn(conn)
    fila, _, _, abierto = _ref(conn, sesion, ref_tipo, ref_id)
    grupo_id = fila.grupo_id if ref_tipo == "caso" else fila["grupo_id"]
    if grupo_id is None or not abierto:
        raise NoAgrupable("Este reporte no está en un grupo abierto.")
    miembros = grupos_db.miembros(conn, grupo_id)
    if ref_tipo == "caso" and miembros and miembros[0]["ref_id"] == ref_id:
        raise NoAgrupable("El caso principal no se separa: separá los otros reportes.")
    telefono = grupos_db.telefono_de(conn, ref_tipo, ref_id)
    grupos_db.separar(conn, ref_tipo, ref_id, sesion.email)
    if ref_tipo != "caso":
        return
    try:
        esperando = "panel" in runtime.estado_caso(ref_id)["siguiente"]
    except Exception:
        esperando = False
    if esperando:
        escritura.cambiar_estado(conn, ref_id, EstadoCaso.PENDIENTE_APROBACION)
        return
    escritura.cambiar_estado(conn, ref_id, EstadoCaso.REGISTRADO)
    telefono = telefono or _vecino(conn, fila.unidad_id).get("telefono")
    (lanzar_caso or runtime.iniciar_caso)(ref_id, telefono)


def opciones_para_agrupar(sesion: Sesion, ref_tipo: str, ref_id: int, conn=None) -> list[dict]:
    """Los elementos abiertos del mismo consorcio y tipo con los que se puede agrupar a mano:
    {ref_tipo, ref_id, texto}. No incluye los de su propio grupo."""
    conn = _conn(conn)
    fila, consorcio_id, tipo, abierto = _ref(conn, sesion, ref_tipo, ref_id)
    if tipo is None or not abierto:
        return []
    propio = fila.grupo_id if ref_tipo == "caso" else fila["grupo_id"]
    if ref_tipo == "caso":
        filas = conn.execute(
            "SELECT caso_id AS id, reclamo_json, grupo_id FROM casos WHERE consorcio_id = ? AND estado = ? AND caso_id <> ?"
            " ORDER BY actualizado DESC LIMIT 30",
            (consorcio_id, EstadoCaso.PENDIENTE_APROBACION.value, ref_id)).fetchall()
        textos = {f["id"]: json.loads(f["reclamo_json"]).get("descripcion", "") for f in filas}
        return [{"ref_tipo": "caso", "ref_id": f["id"], "texto": f"Caso #{f['id']} · {textos[f['id']][:80]}"}
                for f in filas if propio is None or f["grupo_id"] != propio]
    filas = conn.execute(
        "SELECT id, texto, grupo_id FROM derivaciones WHERE consorcio_id = ? AND tipo = ? AND estado = 'pendiente'"
        " AND id <> ? ORDER BY creado DESC LIMIT 30", (consorcio_id, tipo, ref_id)).fetchall()
    return [{"ref_tipo": "derivacion", "ref_id": f["id"], "texto": f["texto"][:80]}
            for f in filas if propio is None or f["grupo_id"] != propio]


def agrupar(sesion: Sesion, ref_tipo: str, ref_id: int, con_tipo: str, con_id: int, conn=None) -> int:
    """Agrupa a mano: el elemento `con` (y todo su grupo) pasa al grupo de `ref`, que queda como
    principal. Mismo consorcio, mismo tipo y los dos abiertos; si no, `NoAgrupable`. Devuelve el
    grupo. La adhesión queda firmada con la cuenta de la sesión."""
    conn = _conn(conn)
    a, cons_a, tipo_a, abierto_a = _ref(conn, sesion, ref_tipo, ref_id)
    b, cons_b, tipo_b, abierto_b = _ref(conn, sesion, con_tipo, con_id)
    if (ref_tipo, ref_id) == (con_tipo, con_id):
        raise NoAgrupable("No se puede agrupar un reporte consigo mismo.")
    if tipo_a is None or tipo_a != tipo_b or cons_a != cons_b:
        raise NoAgrupable("Solo se agrupan reportes del mismo tipo y del mismo edificio.")
    if not (abierto_a and abierto_b):
        raise NoAgrupable("Solo se agrupan reportes que siguen abiertos.")
    if ref_tipo == "caso" and a.estado is not EstadoCaso.PENDIENTE_APROBACION:
        raise NoAgrupable("El caso principal tiene que estar pendiente de aprobación.")

    def grupo_de(ref_t, fila):
        return fila.grupo_id if ref_t == "caso" else fila["grupo_id"]

    def telefono(ref_t, rid, fila):
        return grupos_db.telefono_de(conn, ref_t, rid) or (
            _vecino(conn, fila.unidad_id).get("telefono") if ref_t == "caso" else fila["telefono"])

    destino = grupo_de(ref_tipo, a)
    if destino is None:
        texto = a.reclamo.descripcion if ref_tipo == "caso" else a["texto"]
        destino = grupos_db.crear(conn, cons_a, tipo_a, texto, "comun" if tipo_a == "reclamo" else None)
        grupos_db.sumar(conn, destino, ref_tipo, ref_id, telefono=telefono(ref_tipo, ref_id, a), por=sesion.email)
    origen = grupo_de(con_tipo, b)
    a_mover = ([(m["ref_tipo"], m["ref_id"], m["telefono"]) for m in grupos_db.miembros(conn, origen)]
               if origen is not None else [(con_tipo, con_id, telefono(con_tipo, con_id, b))])
    for rt, rid, tel in a_mover:
        if origen is not None:
            grupos_db.separar(conn, rt, rid, sesion.email)
        grupos_db.sumar(conn, destino, rt, rid, telefono=tel, por=sesion.email)
        if rt == "caso":
            caso = escritura.obtener_caso(conn, rid)
            if caso.estado is not EstadoCaso.AGRUPADO:
                escritura.cambiar_estado(conn, rid, EstadoCaso.AGRUPADO)
    if origen is not None:
        grupos_db.resolver(conn, origen, "descartado")
    return destino
