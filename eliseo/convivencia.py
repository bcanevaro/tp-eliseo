"""Quejas de convivencia contra otra unidad: aviso directo a esa unidad, sin pasar por la administración.

Solo para estos 4 casos (`TIPOS`), que son molestias de convivencia que se arreglan en el momento, no
acusan a nadie de un daño y muchas veces quien molesta no sabe que molesta:

    ruido            música, fiesta, gritos, golpes, perro que ladra o llora
    objetos_pasillo  bicicletas, bolsas, basura o cajas en el pasillo o el palier
    agua_balcon      agua que cae del balcón: riego, goteo del aire acondicionado, ropa que chorrea
    cochera          auto mal estacionado en la cochera que bloquea a otro

Todo lo demás (filtraciones y humedad, olor a humo, peleas o amenazas, daños, obras fuera de horario)
sigue yendo a la administración por el camino de siempre.

Reglas (las decide este código, nunca un LLM):
- La unidad sale del texto ("4°B", "piso 4 depto B", "el de arriba", "el de abajo") y tiene que existir
  en el edificio y no ser la del que se queja. Si no se puede identificar, el bot la pregunta.
- **Tope:** hasta `TOPE_AVISOS` avisos por unidad y tipo en `VENTANA` (30 días). La queja siguiente ya no
  avisa: pasa a la bandeja de la administración con el historial.
- **Mismo episodio:** una queja dentro de `MISMO_EPISODIO` (1 hora) desde el último aviso a esa unidad
  y por ese tipo no manda otro (tres vecinos quejándose de la misma fiesta no agotan el tope).
- El aviso les llega a todos los vecinos registrados de la unidad, sin decir quién se quejó, y es un
  texto fijo (`MENSAJES`), no lo escribe un modelo.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from eliseo.formato import normalizar
from eliseo.plataforma import escritura
from eliseo.schemas import Identidad, MensajeSaliente

log = logging.getLogger(__name__)

TOPE_AVISOS = 3
VENTANA = timedelta(days=30)
MISMO_EPISODIO = timedelta(hours=1)

TIPOS = ("ruido", "objetos_pasillo", "agua_balcon", "cochera")

NOMBRES = {
    "ruido": "ruido",
    "objetos_pasillo": "objetos en el pasillo",
    "agua_balcon": "agua que cae del balcón",
    "cochera": "auto mal estacionado en la cochera",
}

# Lo que recibe la unidad. {unidad}: su etiqueta ("4°B").
MENSAJES = {
    "ruido": ("Hola, te escribe Eliseo, el asistente de la administración del edificio. Algunos vecinos nos "
              "avisaron que se escuchan ruidos fuertes desde tu unidad ({unidad}): música, golpes o un perro que "
              "ladra. ¿Podés bajar el volumen o revisarlo? Gracias por colaborar con la convivencia."),
    "objetos_pasillo": ("Hola, te escribe Eliseo, el asistente de la administración del edificio. Nos avisaron que "
                        "hay cosas en el pasillo o el palier frente a tu unidad ({unidad}), como bicicletas, bolsas "
                        "o basura. ¿Podés guardarlas? Los espacios comunes tienen que quedar libres. Gracias."),
    "agua_balcon": ("Hola, te escribe Eliseo, el asistente de la administración del edificio. Nos avisaron que cae "
                    "agua desde el balcón o el aire acondicionado de tu unidad ({unidad}) hacia abajo. ¿Podés "
                    "revisar el riego de las plantas, el goteo del aire o la ropa colgada? Gracias."),
    "cochera": ("Hola, te escribe Eliseo, el asistente de la administración del edificio. Nos avisaron que un auto "
                "de tu unidad ({unidad}) está mal estacionado en la cochera y no deja salir a otro vehículo. "
                "¿Podés moverlo cuanto antes? Gracias."),
}
ULTIMO_AVISO = " Si siguen llegando quejas por esto, va a intervenir la administración."

# Lo que se le contesta a quien se quejó.
PEDIDOS = {
    "ruido": "baje el volumen",
    "objetos_pasillo": "despeje el pasillo",
    "agua_balcon": "revise de dónde cae el agua",
    "cochera": "mueva el auto",
}
RESPUESTA_AVISADO = ("Listo, le mandé un aviso a la unidad {unidad} para que {pedido}. No le dije quién lo "
                     "reportó.")
RESPUESTA_REPETIDO = ("Ya le avisamos a la unidad {unidad} hace un rato por esto. Si sigue pasando más tarde, "
                      "escribime de nuevo.")
RESPUESTA_DERIVADO = ("La unidad {unidad} ya recibió {avisos} avisos por esto en el último mes, así que esta vez se "
                      "lo pasé a la administración para que intervenga. Te responden por acá.")
RESPUESTA_YA_DERIVADO = ("La administración ya está al tanto de esto con la unidad {unidad} y lo está viendo. Te "
                         "avisamos por acá.")
RESPUESTA_SIN_VECINOS = ("No tengo a nadie registrado en la unidad {unidad} para avisarle, así que se lo pasé a la "
                         "administración. Te responden por acá.")
PEDIR_UNIDAD = "¿De qué unidad viene? Decime el piso y el departamento, por ejemplo 4°B."
SIN_UNIDAD = ("No logro identificar la unidad, así que se lo pasé a la administración para que lo vea. Te "
              "responden por acá.")


@dataclass
class Resultado:
    accion: str  # avisado | repetido | derivado | ya_derivado | sin_vecinos
    unidad: str
    respuesta: str
    avisos_previos: int = 0
    derivacion_id: int | None = None


# ---------------------------------------------------------------- detección por reglas

# Lo usa el intake sin LLM (modo reglas o proxy caído). Cada tipo: (palabras que alcanzan solas,
# [(palabras del qué, palabras del dónde)] que tienen que aparecer juntas).
_PALABRAS = {
    "ruido": (["ruido", "musica", "fiesta", "gritan", "gritos", "ladra", "ladrido", "aulla", "golpes", "volumen",
               "taconeo", "parlante"], []),
    "objetos_pasillo": ([], [(["bici", "bolsa", "basura", "caja", "cosas", "objeto", "cochecito", "zapatos"],
                              ["pasillo", "palier", "rellano"])]),
    "agua_balcon": ([], [(["agua", "gotea", "goteo", "chorrea", "moja", "cae"],
                          ["balcon", "aire acondicionado", "plantas", "riega", "maceta", "ropa colgada"])]),
    "cochera": ([], [(["auto", "camioneta", "moto", "estacion", "bloque", "tapa", "no puedo salir"],
                      ["cochera", "garage", "garaje"])]),
}
# Lo que no es convivencia aunque nombre esas palabras (va por reclamo o reglamento).
_NO_CONVIVENCIA = ["humedad", "filtra", "mancha", "obra", "puedo", "se puede", "reglamento", "horario permitido"]


def detectar_tipo(texto: str) -> str | None:
    """El tipo de convivencia que describe el texto, o None. Solo para quejas contra otra unidad."""
    t = normalizar(texto)
    if any(p in t for p in _NO_CONVIVENCIA):
        return None
    for tipo, (solas, juntas) in _PALABRAS.items():
        if any(p in t for p in solas) or any(any(a in t for a in qs) and any(b in t for b in ds) for qs, ds in juntas):
            return tipo
    return None


# ---------------------------------------------------------------- unidad

_PISO = r"(pb|\d{1,2})"
_DEPTO = r"([a-z])"
_PATRONES_UNIDAD = [
    rf"\b{_PISO}\s*[°º]\s*{_DEPTO}\b",                                                       # 4°B, 4 ° b
    rf"\b{_PISO}{_DEPTO}\b",                                                                  # 4b, pba
    rf"\b{_PISO}\s*(?:er|do|ro|to|vo|mo|no)\s*{_DEPTO}\b",                                    # 4to B, 1er A
    rf"\bpiso\s*{_PISO}\s*,?\s*(?:y\s*)?(?:depto|dpto|dto|departamento)?\.?\s*{_DEPTO}\b",    # piso 4 depto B
    rf"\b(?:depto|dpto|dto|departamento|unidad|uf)\.?\s*{_PISO}\s*[°º]?\s*{_DEPTO}\b",        # depto 4 B
]
_ARRIBA = re.compile(r"\b(de arriba|del piso de arriba|arriba mio|arriba de mi|encima)\b")
_ABAJO = re.compile(r"\b(de abajo|del piso de abajo|abajo mio|abajo de mi|debajo)\b")
_AL_LADO = re.compile(r"\b(de al lado|de enfrente|del costado|vecino de piso)\b")


def _unidades(conn, consorcio_id: str) -> list[dict]:
    return [dict(f) for f in conn.execute(
        "SELECT unidad_id, unidad, piso, depto FROM unidades WHERE consorcio_id = ? ORDER BY piso, depto",
        (consorcio_id,)).fetchall()]


def resolver_unidad(conn, reportante: Identidad, *textos: str | None) -> dict | None:
    """La unidad de la que se quejan ({unidad_id, unidad, piso, depto}) o None si no se puede saber
    con certeza. Prueba los textos en orden (primero lo que extrajo el intake, después el mensaje)."""
    unidades = _unidades(conn, reportante.consorcio_id)
    por_piso_depto = {(int(u["piso"]), u["depto"].upper()): u for u in unidades}
    propia = next((u for u in unidades if u["unidad_id"] == reportante.unidad_id), None)
    for texto in textos:
        if not texto:
            continue
        t = normalizar(texto)
        for patron in _PATRONES_UNIDAD:
            for m in re.finditer(patron, t):
                piso = 0 if m.group(1) == "pb" else int(m.group(1))
                u = por_piso_depto.get((piso, m.group(2).upper()))
                if u and u["unidad_id"] != reportante.unidad_id:
                    return u
        if propia is None:
            continue
        piso, depto = int(propia["piso"]), propia["depto"].upper()
        if _ARRIBA.search(t) and (u := por_piso_depto.get((piso + 1, depto))):
            return u
        if _ABAJO.search(t) and (u := por_piso_depto.get((piso - 1, depto))):
            return u
        if _AL_LADO.search(t):
            mismo_piso = [u for u in unidades if int(u["piso"]) == piso and u["unidad_id"] != propia["unidad_id"]]
            if len(mismo_piso) == 1:
                return mismo_piso[0]
    return None


# ---------------------------------------------------------------- aviso

def _fecha(valor) -> datetime:
    return datetime.strptime(str(valor)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def _texto_bd(momento: datetime) -> str:
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _registrar(conn, reportante: Identidad, unidad: dict, tipo: str, texto: str, resultado: str, ahora: datetime,
               derivacion_id: int | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO avisos_convivencia (consorcio_id, unidad_id, tipo, telefono, texto, resultado, derivacion_id,"
        " creado) VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (reportante.consorcio_id, unidad["unidad_id"], tipo, reportante.telefono, texto, resultado, derivacion_id,
         _texto_bd(ahora)))
    fila = cur.fetchone()
    conn.commit()
    return fila["id"]


def _telefonos_de_unidad(conn, unidad_id: str) -> list[str]:
    return [f["telefono"] for f in conn.execute(
        "SELECT telefono FROM vecinos WHERE unidad_id = ? ORDER BY telefono", (unidad_id,)).fetchall()]


def mensaje_para_la_unidad(tipo: str, unidad: str, ultimo: bool = False) -> str:
    return MENSAJES[tipo].format(unidad=unidad) + (ULTIMO_AVISO if ultimo else "")


def _derivar(conn, reportante: Identidad, unidad: dict, tipo: str, texto: str, avisos: list[str],
             motivo: str) -> int:
    """La queja pasa a la bandeja (como pedido de hablar con una persona) con el historial de avisos."""
    if motivo == "tope":
        resumen = (f"Queja de convivencia ({NOMBRES[tipo]}) contra el {unidad['unidad']}: ya se le mandaron "
                   f"{len(avisos)} avisos automáticos en los últimos {VENTANA.days} días.")
    else:
        resumen = (f"Queja de convivencia ({NOMBRES[tipo]}) contra el {unidad['unidad']}: no hay vecinos "
                   "registrados en esa unidad para avisarles.")
    return escritura.crear_derivacion(
        conn, "hablar_con_admin", f"{resumen} Mensaje del vecino: «{texto}»",
        consorcio_id=reportante.consorcio_id, unidad_id=reportante.unidad_id, telefono=reportante.telefono,
        detalle={"convivencia": {"tipo": tipo, "nombre": NOMBRES[tipo], "unidad_id": unidad["unidad_id"],
                                 "unidad": unidad["unidad"], "motivo": motivo, "avisos": avisos}})


def registrar_queja(conn, reportante: Identidad, unidad: dict, tipo: str, texto: str,
                    ahora: datetime | None = None) -> Resultado:
    """Decide qué hacer con una queja contra `unidad` y lo hace: avisar, no repetir o derivar."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo de convivencia desconocido: {tipo}")
    ahora = ahora or datetime.now(timezone.utc)
    etiqueta = unidad["unidad"]
    previas = conn.execute(
        "SELECT resultado, creado, derivacion_id FROM avisos_convivencia"
        " WHERE unidad_id = ? AND tipo = ? AND creado >= ? ORDER BY creado, id",
        (unidad["unidad_id"], tipo, _texto_bd(ahora - VENTANA))).fetchall()
    avisos = [_fecha(p["creado"]) for p in previas if p["resultado"] == "avisado"]
    fechas = [_texto_bd(a) for a in avisos]

    derivaciones = [p["derivacion_id"] for p in previas if p["resultado"] == "derivado" and p["derivacion_id"]]
    if derivaciones:
        abierta = conn.execute("SELECT estado FROM derivaciones WHERE id = ?", (derivaciones[-1],)).fetchone()
        if abierta and abierta["estado"] == "pendiente":
            _registrar(conn, reportante, unidad, tipo, texto, "ya_derivado", ahora, derivaciones[-1])
            return Resultado("ya_derivado", etiqueta, RESPUESTA_YA_DERIVADO.format(unidad=etiqueta), len(avisos),
                             derivaciones[-1])

    if avisos and ahora - avisos[-1] < MISMO_EPISODIO:
        _registrar(conn, reportante, unidad, tipo, texto, "repetido", ahora)
        return Resultado("repetido", etiqueta, RESPUESTA_REPETIDO.format(unidad=etiqueta), len(avisos))

    if len(avisos) >= TOPE_AVISOS:
        derivacion_id = _derivar(conn, reportante, unidad, tipo, texto, fechas, "tope")
        _registrar(conn, reportante, unidad, tipo, texto, "derivado", ahora, derivacion_id)
        return Resultado("derivado", etiqueta, RESPUESTA_DERIVADO.format(unidad=etiqueta, avisos=len(avisos)),
                         len(avisos), derivacion_id)

    telefonos = _telefonos_de_unidad(conn, unidad["unidad_id"])
    if not telefonos:
        derivacion_id = _derivar(conn, reportante, unidad, tipo, texto, fechas, "sin_vecinos")
        _registrar(conn, reportante, unidad, tipo, texto, "sin_vecinos", ahora, derivacion_id)
        return Resultado("sin_vecinos", etiqueta, RESPUESTA_SIN_VECINOS.format(unidad=etiqueta), len(avisos),
                         derivacion_id)

    aviso_id = _registrar(conn, reportante, unidad, tipo, texto, "avisado", ahora)
    mensaje = MensajeSaliente(texto=mensaje_para_la_unidad(tipo, etiqueta, ultimo=len(avisos) + 1 == TOPE_AVISOS))
    for telefono in telefonos:
        escritura.encolar_mensaje(conn, f"vecino:{telefono}", mensaje, clave=f"convivencia:{aviso_id}:{telefono}")
    log.info("Convivencia: aviso %d de %s a %s (%d/%d)", aviso_id, tipo, unidad["unidad_id"], len(avisos) + 1,
             TOPE_AVISOS)
    return Resultado("avisado", etiqueta, RESPUESTA_AVISADO.format(unidad=etiqueta, pedido=PEDIDOS[tipo]),
                     len(avisos))


def derivar_sin_unidad(conn, reportante: Identidad, tipo: str, texto: str) -> int:
    """No se pudo identificar la unidad ni preguntando: lo ve una persona."""
    return escritura.crear_derivacion(
        conn, "hablar_con_admin",
        f"Queja de convivencia ({NOMBRES[tipo]}) sin unidad identificada. Mensaje del vecino: «{texto}»",
        consorcio_id=reportante.consorcio_id, unidad_id=reportante.unidad_id, telefono=reportante.telefono,
        detalle={"convivencia": {"tipo": tipo, "nombre": NOMBRES[tipo], "unidad_id": None, "unidad": None,
                                 "motivo": "sin_unidad", "avisos": []}})
