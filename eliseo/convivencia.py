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
- La unidad sale del texto ("4°B", "piso 4 depto B", "el de arriba", "el de abajo", o el nombre de un vecino
  registrado: "la de Valeria Soto", "los Vidal") y tiene que existir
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
PEDIR_UNIDAD = "Entiendo. ¿De qué departamento viene? Decime el piso y la letra, por ejemplo 4°B."
# Ya dijo el piso pero no el departamento: se ofrecen las unidades de ese piso.
PEDIR_DEPTO = "¿De cuál del {piso}? {opciones}"
# Nombró a alguien y hay más de una unidad con ese nombre: se pregunta el piso sin decir quién vive dónde.
PEDIR_PISO_NOMBRE = "Hay más de un vecino con ese nombre en el edificio. ¿En qué piso vive?"
REPREGUNTAR_UNIDAD = ("No me queda claro cuál es. ¿Me decís el piso y la letra del departamento? Por ejemplo, "
                      "4°B o «cuarto piso, B».")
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
_NO_CONVIVENCIA = ["humedad", "filtra", "mancha", "obra", "reglamento", "horario permitido"]
# Una pregunta sobre si algo se puede hacer es del reglamento ("¿se puede hacer ruido a la noche?"), pero
# "no se puede dormir" es una queja.
_PREGUNTA_PERMISO = re.compile(r"^\W*(se puede|puedo|podemos|esta permitido|hasta que hora|a partir de que hora)\b|"
                               r"(se puede|puedo|esta permitido)[^?]*\?")


def detectar_tipo(texto: str) -> str | None:
    """El tipo de convivencia que describe el texto, o None. Solo para quejas contra otra unidad."""
    t = normalizar(texto)
    if any(p in t for p in _NO_CONVIVENCIA) or _PREGUNTA_PERMISO.search(t):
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


_ORDINALES = {"primer": 1, "primero": 1, "segundo": 2, "tercer": 3, "tercero": 3, "cuarto": 4, "quinto": 5,
              "sexto": 6, "septimo": 7, "setimo": 7, "octavo": 8, "noveno": 9, "decimo": 10}
_ORDINAL = "|".join(_ORDINALES)
_PATRONES_PISO = [
    rf"\bpiso\s*(pb|\d{{1,2}})\b",                                                 # piso 4
    rf"\b(\d{{1,2}})\s*(?:[°º]|er|do|ro|to|vo|mo|no)?\s*piso\b",                  # 4 piso, 4to piso
    rf"\b({_ORDINAL})\s*piso\b",                                                  # cuarto piso
    rf"\bpiso\s*({_ORDINAL})\b",                                                  # piso cuarto
    r"\b(planta baja|pb)\b",
]
_DEPTO_SOLO = re.compile(r"(?:(?:es|son)\s+)?(?:(?:el|la|los|las|del|de la|de los|depto|dpto|dto|departamento|"
                         r"letra|unidad)\s+)?([a-h])")
_DEPTO_EN_TEXTO = re.compile(r"\b(?:depto|dpto|dto|departamento|letra)\.?\s*([a-h])\b")


def _numero_piso(valor: str) -> int:
    if valor in ("pb", "planta baja"):
        return 0
    return _ORDINALES[valor] if valor in _ORDINALES else int(valor)


def piso_y_depto(texto: str | None) -> tuple[int | None, str | None]:
    """Lo que dice el texto de la unidad aunque esté incompleto: "cuarto piso" → (4, None),
    "del b" → (None, "B"), "cuarto B" → (4, "B")."""
    if not texto:
        return None, None
    t = " ".join(re.sub(r"[^\w\s°º]", " ", normalizar(texto)).split())
    piso = depto = None
    for patron in _PATRONES_PISO:
        if m := re.search(patron, t):
            piso = _numero_piso(m.group(1))
            break
    if m := re.search(rf"\b({_ORDINAL})\s+([a-h])\b", t):
        piso, depto = _numero_piso(m.group(1)), m.group(2).upper()
    if depto is None and (m := _DEPTO_EN_TEXTO.search(t)):
        depto = m.group(1).upper()
    if depto is None and (m := _DEPTO_SOLO.fullmatch(t)):
        depto = m.group(1).upper()
    if piso is None and (m := re.fullmatch(r"(?:(?:el|la|del|de la|en el)\s+)?(\d{1,2})", t)):
        piso = int(m.group(1))
    return piso, depto


# ---------------------------------------------------------------- unidad por el nombre de un vecino

# Una palabra suelta del nombre ("Clara", "Correa", "Lagos") también es una palabra común: vale solo si
# está en mayúscula o la precede una de estas ("la de Clara", "los Vidal", "la familia Correa").
_ANTES_DEL_NOMBRE = {"de", "del", "la", "el", "los", "las", "a", "al", "con", "familia", "flia", "senor", "senora",
                     "sr", "sra", "vecino", "vecina", "chico", "chica", "nene", "nena", "hijo", "hija"}
_NO_SON_NOMBRE = {"de", "del", "la", "las", "los", "el", "y", "san", "santa"}


def _palabras(texto: str) -> list[tuple[str, str]]:
    """(palabra como está escrita, normalizada), en orden."""
    return [(w, normalizar(w)) for w in re.findall(r"[^\W\d_]+", texto)]


def _nombrado(palabras: list[tuple[str, str]], nombre: str) -> bool:
    """Si el texto nombra a este vecino: el nombre completo (o dos palabras seguidas de él), o una sola
    palabra con la marca de nombre propio (mayúscula, una palabra como "de" o "los" antes, o el nombre de pila
    al empezar el mensaje)."""
    partes = [t for t in normalizar(nombre).split() if t not in _NO_SON_NOMBRE and len(t) >= 3]
    if not partes:
        return False
    normas = [n for _, n in palabras]
    for i in range(len(normas) - 1):  # dos palabras seguidas del nombre: "Valeria Soto", "Ernesto Vidal"
        if normas[i] in partes and normas[i + 1] in partes and normas[i] != normas[i + 1]:
            return True
    for i, (escrita, norma) in enumerate(palabras):
        if norma in partes and (escrita[:1].isupper() or (i > 0 and normas[i - 1] in _ANTES_DEL_NOMBRE)
                                or (i == 0 and norma == partes[0])):  # "valeria tiene la música fuerte"
            return True
    return False


def unidades_por_nombre(conn, reportante: Identidad, texto: str | None) -> list[dict]:
    """Las unidades (sin la del que se queja) de los vecinos registrados que nombra el texto, cada una con
    `nombrado`: el nombre del vecino. Una sola: es esa; varias: el nombre no alcanza para saber cuál."""
    if not texto:
        return []
    palabras = _palabras(texto)
    filas = conn.execute(
        "SELECT u.unidad_id, u.unidad, u.piso, u.depto, v.nombre FROM vecinos v JOIN unidades u USING (unidad_id)"
        " WHERE u.consorcio_id = ? AND u.unidad_id <> ? ORDER BY u.piso, u.depto, v.nombre",
        (reportante.consorcio_id, reportante.unidad_id)).fetchall()
    encontradas: dict[str, dict] = {}
    for f in filas:
        if f["unidad_id"] not in encontradas and _nombrado(palabras, f["nombre"]):
            encontradas[f["unidad_id"]] = {"unidad_id": f["unidad_id"], "unidad": f["unidad"], "piso": f["piso"],
                                           "depto": f["depto"], "nombrado": f["nombre"]}
    return list(encontradas.values())


def menciona_unidad(texto: str | None) -> bool:
    return any(piso_y_depto(texto))


def unidades_del_piso(conn, reportante: Identidad, piso: int) -> list[dict]:
    """Las unidades de ese piso, sin la del que se queja."""
    return [u for u in _unidades(conn, reportante.consorcio_id)
            if int(u["piso"]) == piso and u["unidad_id"] != reportante.unidad_id]


def resolver_unidad(conn, reportante: Identidad, *textos: str | None, piso: int | None = None,
                    depto: str | None = None) -> dict | None:
    """La unidad de la que se quejan ({unidad_id, unidad, piso, depto}) o None si no se puede saber
    con certeza. Prueba los textos en orden (primero lo que extrajo el intake, después el mensaje).
    `piso` y `depto` son lo que el vecino ya dijo en un mensaje anterior ("cuarto piso" → ahora "del b").
    Si la encontró por el nombre de un vecino, lleva además `nombrado` (para no contestar con la unidad).
    Con `piso` ya dicho, un nombre que está en varias unidades se resuelve si una sola es de ese piso."""
    unidades = _unidades(conn, reportante.consorcio_id)
    por_piso_depto = {(int(u["piso"]), u["depto"].upper()): u for u in unidades}
    propia = next((u for u in unidades if u["unidad_id"] == reportante.unidad_id), None)
    for texto in textos:
        if not texto:
            continue
        t = normalizar(texto)
        p, d = piso_y_depto(texto)
        p, d = (p if p is not None else piso), (d or depto)
        if p is not None and d and (u := por_piso_depto.get((p, d))) and u["unidad_id"] != reportante.unidad_id:
            return u
        for patron in _PATRONES_UNIDAD:
            for m in re.finditer(patron, t):
                n = 0 if m.group(1) == "pb" else int(m.group(1))
                u = por_piso_depto.get((n, m.group(2).upper()))
                if u and u["unidad_id"] != reportante.unidad_id:
                    return u
        nombradas = unidades_por_nombre(conn, reportante, texto)
        if p is not None and len(nombradas) > 1:
            nombradas = [u for u in nombradas if int(u["piso"]) == p]
        if len(nombradas) == 1:
            return nombradas[0]
        if propia is None:
            continue
        mi_piso, mi_depto = int(propia["piso"]), propia["depto"].upper()
        if _ARRIBA.search(t) and (u := por_piso_depto.get((mi_piso + 1, mi_depto))):
            return u
        if _ABAJO.search(t) and (u := por_piso_depto.get((mi_piso - 1, mi_depto))):
            return u
        if _AL_LADO.search(t):
            mismo_piso = [u for u in unidades if int(u["piso"]) == mi_piso and u["unidad_id"] != propia["unidad_id"]]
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
    """Decide qué hacer con una queja contra `unidad` y lo hace: avisar, no repetir o derivar. Si el vecino
    la nombró por una persona (`unidad["nombrado"]`), la respuesta dice "la unidad de <nombre>" y no el
    número: el bot no le cuenta a nadie dónde vive cada uno. El aviso y la bandeja llevan la unidad."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo de convivencia desconocido: {tipo}")
    ahora = ahora or datetime.now(timezone.utc)
    etiqueta = unidad["unidad"]
    para_el_vecino = f"de {unidad['nombrado']}" if unidad.get("nombrado") else etiqueta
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
            return Resultado("ya_derivado", etiqueta, RESPUESTA_YA_DERIVADO.format(unidad=para_el_vecino), len(avisos),
                             derivaciones[-1])

    if avisos and ahora - avisos[-1] < MISMO_EPISODIO:
        _registrar(conn, reportante, unidad, tipo, texto, "repetido", ahora)
        return Resultado("repetido", etiqueta, RESPUESTA_REPETIDO.format(unidad=para_el_vecino), len(avisos))

    if len(avisos) >= TOPE_AVISOS:
        derivacion_id = _derivar(conn, reportante, unidad, tipo, texto, fechas, "tope")
        _registrar(conn, reportante, unidad, tipo, texto, "derivado", ahora, derivacion_id)
        return Resultado("derivado", etiqueta, RESPUESTA_DERIVADO.format(unidad=para_el_vecino, avisos=len(avisos)),
                         len(avisos), derivacion_id)

    telefonos = _telefonos_de_unidad(conn, unidad["unidad_id"])
    if not telefonos:
        derivacion_id = _derivar(conn, reportante, unidad, tipo, texto, fechas, "sin_vecinos")
        _registrar(conn, reportante, unidad, tipo, texto, "sin_vecinos", ahora, derivacion_id)
        return Resultado("sin_vecinos", etiqueta, RESPUESTA_SIN_VECINOS.format(unidad=para_el_vecino), len(avisos),
                         derivacion_id)

    aviso_id = _registrar(conn, reportante, unidad, tipo, texto, "avisado", ahora)
    mensaje = MensajeSaliente(texto=mensaje_para_la_unidad(tipo, etiqueta, ultimo=len(avisos) + 1 == TOPE_AVISOS))
    for telefono in telefonos:
        escritura.encolar_mensaje(conn, f"vecino:{telefono}", mensaje, clave=f"convivencia:{aviso_id}:{telefono}")
    log.info("Convivencia: aviso %d de %s a %s (%d/%d)", aviso_id, tipo, unidad["unidad_id"], len(avisos) + 1,
             TOPE_AVISOS)
    return Resultado("avisado", etiqueta, RESPUESTA_AVISADO.format(unidad=para_el_vecino, pedido=PEDIDOS[tipo]),
                     len(avisos))


def derivar_sin_unidad(conn, reportante: Identidad, tipo: str, texto: str) -> int:
    """No se pudo identificar la unidad ni preguntando: lo ve una persona."""
    return escritura.crear_derivacion(
        conn, "hablar_con_admin",
        f"Queja de convivencia ({NOMBRES[tipo]}) sin unidad identificada. Mensaje del vecino: «{texto}»",
        consorcio_id=reportante.consorcio_id, unidad_id=reportante.unidad_id, telefono=reportante.telefono,
        detalle={"convivencia": {"tipo": tipo, "nombre": NOMBRES[tipo], "unidad_id": None, "unidad": None,
                                 "motivo": "sin_unidad", "avisos": []}})
