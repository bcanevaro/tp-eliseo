"""Atención humana: la administración toma la conversación de un vecino que pidió hablar con alguien.

    pide hablar ──→ esperando: el bot sigue contestando y todo se anota en el chat del pedido
                    (la administración lo ve en la bandeja)
    la administración escribe ──→ atendida: el bot no contesta; cada mensaje del vecino se anota,
                    se marca como nuevo en la bandeja y se avisa al chat de la administración
    "Terminar conversación" ──→ el pedido se cierra, el vecino recibe un aviso y vuelve el bot

Si la administración deja de escribir por más de VIGENCIA, el bot vuelve a contestar aunque el pedido
siga abierto, para que el vecino no quede hablándole a nadie (lo que escribe se sigue anotando).
"""
from datetime import datetime, timedelta, timezone

from eliseo import textos
from eliseo.plataforma import escritura
from eliseo.schemas import Identidad, MensajeSaliente

VIGENCIA = timedelta(hours=24)
MAX_AVISO = 300  # caracteres del mensaje del vecino que van en el aviso al chat de la administración


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _fecha(valor) -> datetime:
    texto = str(valor).replace("T", " ")[:19]
    return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def pedido_abierto(conn, ident: Identidad) -> dict | None:
    """El pedido de hablar con la administración del vecino que sigue pendiente (el más reciente).
    Las quejas de convivencia derivadas no cuentan: no son un pedido de conversación."""
    for d in conn.execute(
            "SELECT * FROM derivaciones WHERE consorcio_id = ? AND telefono = ? AND tipo = 'hablar_con_admin'"
            " AND estado = 'pendiente' ORDER BY id DESC", (ident.consorcio_id, ident.telefono)).fetchall():
        if "convivencia" not in (d["detalle_json"] or ""):
            return dict(d)
    return None


def atendida(conn, derivacion_id: int, ahora: datetime | None = None) -> bool:
    """La administración tomó la conversación: escribió en el chat del pedido hace menos de VIGENCIA."""
    fila = conn.execute("SELECT MAX(creado) AS ultimo FROM mensajes_derivacion WHERE derivacion_id = ?"
                        " AND de = 'administracion'", (derivacion_id,)).fetchone()
    if not fila or not fila["ultimo"]:
        return False
    return (ahora or _ahora()) - _fecha(fila["ultimo"]) < VIGENCIA


def conversacion_atendida(conn, ident: Identidad) -> dict | None:
    """El pedido cuya conversación tiene tomada la administración, o None si contesta el bot."""
    d = pedido_abierto(conn, ident)
    return d if d and atendida(conn, d["id"]) else None


def anotar(conn, derivacion_id: int, de: str, texto: str, autor: str | None = None, leido: bool = False) -> int:
    cur = conn.execute(
        "INSERT INTO mensajes_derivacion (derivacion_id, de, texto, autor, leido, creado) VALUES (?, ?, ?, ?, ?, ?)"
        " RETURNING id",
        (derivacion_id, de, texto, autor, 1 if leido or de != "vecino" else 0,
         _ahora().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    return cur.fetchone()["id"]


def mensajes(conn, derivacion_id: int) -> list[dict]:
    return [dict(f) for f in conn.execute(
        "SELECT id, de, texto, autor, leido, creado FROM mensajes_derivacion WHERE derivacion_id = ? ORDER BY id",
        (derivacion_id,)).fetchall()]


def no_leidos(conn, derivacion_ids: list[int]) -> dict[int, dict]:
    """Por pedido: cuántos mensajes del vecino no vio la administración, el último y cuándo llegó."""
    if not derivacion_ids:
        return {}
    marcas = ", ".join("?" for _ in derivacion_ids)
    resultado: dict[int, dict] = {}
    for f in conn.execute(
            f"SELECT derivacion_id, texto, creado FROM mensajes_derivacion WHERE derivacion_id IN ({marcas})"
            " AND de = 'vecino' AND leido = 0 ORDER BY id", derivacion_ids).fetchall():
        r = resultado.setdefault(f["derivacion_id"], {"cantidad": 0})
        r.update(cantidad=r["cantidad"] + 1, ultimo=f["texto"], creado=f["creado"])
    return resultado


def marcar_leidos(conn, derivacion_id: int) -> None:
    conn.execute("UPDATE mensajes_derivacion SET leido = 1 WHERE derivacion_id = ? AND leido = 0", (derivacion_id,))
    conn.commit()


# ---------------------------------------------------------------- del lado del vecino (bot)

def recibir(conn, ident: Identidad, derivacion: dict, texto: str) -> None:
    """Un mensaje del vecino mientras la administración tiene la conversación: se anota (nuevo, para la
    bandeja) y se avisa al chat de la administración. El bot no contesta."""
    mensaje_id = anotar(conn, derivacion["id"], "vecino", texto)
    corto = texto if len(texto) <= MAX_AVISO else texto[:MAX_AVISO] + "…"
    aviso = textos.AVISO_MENSAJE_VECINO.format(nombre=ident.nombre, unidad=ident.unidad, texto=corto)
    escritura.encolar_mensaje(conn, f"admin:{ident.consorcio_id}", MensajeSaliente(texto=aviso),
                              clave=f"atencion:{mensaje_id}:aviso")


def anotar_turno(conn, ident: Identidad, texto: str, salidas: list[MensajeSaliente]) -> None:
    """Mientras el pedido espera a la administración, el bot sigue contestando y todo queda en el chat
    del pedido para que la administración vea lo que pasó desde que el vecino pidió hablar."""
    d = pedido_abierto(conn, ident)
    if d is None or atendida(conn, d["id"]):
        return
    if texto:
        anotar(conn, d["id"], "vecino", texto)
    for s in salidas:
        anotar(conn, d["id"], "eliseo", s.texto)


# ---------------------------------------------------------------- del lado de la administración (panel)

def escribir(conn, derivacion: dict, texto: str, autor: str) -> bool:
    """La administración le escribe al vecino: sale por Telegram como mensaje de la administración y,
    desde ahí, el bot no contesta hasta que se termine la conversación."""
    texto = texto.strip()
    if not texto:
        raise ValueError("El mensaje no puede estar vacío")
    mensaje_id = anotar(conn, derivacion["id"], "administracion", texto, autor=autor)
    marcar_leidos(conn, derivacion["id"])
    return escritura.encolar_mensaje(conn, f"vecino:{derivacion['telefono']}",
                                     MensajeSaliente(texto=texto, de_la_administracion=True, boton_hablar=False),
                                     clave=f"derivacion:{derivacion['id']}:mensaje:{mensaje_id}")


def terminar(conn, derivacion: dict, autor: str) -> None:
    """La administración da por terminada la conversación: se le avisa al vecino y vuelve el bot (y el
    botón de hablar con la administración en el teclado)."""
    texto = textos.CONVERSACION_TERMINADA
    anotar(conn, derivacion["id"], "eliseo", texto)
    marcar_leidos(conn, derivacion["id"])
    escritura.encolar_mensaje(conn, f"vecino:{derivacion['telefono']}", MensajeSaliente(texto=texto),
                              clave=f"derivacion:{derivacion['id']}:terminada")
    escritura.resolver_derivacion(conn, derivacion["id"], f"conversación terminada por {autor}")
