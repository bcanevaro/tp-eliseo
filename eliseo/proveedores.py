"""Proveedores del edificio (change proveedores-y-presupuestos): a quién llamar para cada rubro.

Los carga la administración en la sección Documentos del edificio. Los usan:
- el bot, para contestar "se me rompió el aire, ¿a quién llamo?" con el teléfono del técnico, sin abrir
  un caso (`responder`);
- el Planificador, para nombrar al proveedor del rubro en los pasos del plan.

Los teléfonos salen siempre de la base, nunca del LLM: el LLM a lo sumo elige un rubro de `RUBROS`.
"""
from __future__ import annotations

import re

from eliseo.formato import normalizar
from eliseo.plataforma.db import Conexion

# rubro → palabras (normalizadas, sin tildes) que lo delatan en un mensaje o en un dictamen.
RUBROS: dict[str, tuple[str, ...]] = {
    "Aire acondicionado": ("aire acondicionado", "aire", "split", "climatiz*", "calefaccion por aire"),
    "Plomería": ("plomer*", "cano", "canos", "caneria", "montante", "desague", "inodoro", "canilla", "griferia",
                 "perdida de agua", "filtracion", "humedad", "goteo", "gotea", "tanque", "bomba de agua", "cloaca"),
    "Gas": ("gas", "gasista", "calefon", "termotanque", "caldera", "estufa", "anafe", "hornalla"),
    "Electricidad": ("electric*", "luz", "luces", "enchufe", "tablero", "disyuntor", "termica", "cable", "lampara",
                     "corto"),
    "Cerrajería": ("cerraj*", "cerradura", "llave", "llaves", "puerta trabada", "me quede afuera", "candado"),
    "Ascensores": ("ascensor", "ascensores", "elevador"),
    "Portero eléctrico": ("portero electrico", "portero", "timbre", "intercomunicador"),
    "Impermeabilización": ("impermeabiliz*", "membrana", "terraza", "techo", "azotea"),
    "Albañilería y pintura": ("albanil*", "revoque", "pintura", "pintar", "pared", "fisura", "grieta", "rajadura"),
    "Vidriería": ("vidrio", "vidrios", "ventana rota", "cristal"),
    "Fumigación": ("fumig*", "cucaracha", "rata", "ratas", "raton", "plaga", "hormiga"),
    "Electrodomésticos": ("heladera", "lavarropas", "secarropas", "lavavajillas", "microondas", "horno"),
    "Limpieza": ("limpieza", "limpiar", "basura"),
    "Otro": (),
}
MAX_NOMBRE = 80
MAX_TELEFONO = 30
MAX_NOTAS = 200


def rubros() -> list[str]:
    return list(RUBROS)


def rubro_valido(rubro: str | None) -> str | None:
    """El rubro tal como está en `RUBROS`, aunque llegue sin tildes o en minúsculas; None si no existe."""
    if not rubro:
        return None
    buscado = normalizar(rubro)
    return next((r for r in RUBROS if normalizar(r) == buscado), None)


def _patron(palabra: str) -> str:
    """Palabra entera, o prefijo si termina en * ("plomer*": plomero, plomería)."""
    if palabra.endswith("*"):
        return r"\b" + re.escape(palabra[:-1])
    return r"\b" + re.escape(palabra) + r"\b"


# Síntomas: cuentan menos que el nombre de la cosa rota ("el aire gotea" es del técnico de aire).
_SINTOMAS = {"humedad", "goteo", "gotea", "filtracion", "perdida de agua", "corto", "pared", "techo", "basura"}


def rubros_en_texto(texto: str | None) -> list[str]:
    """Los rubros que el texto menciona, del más probable al menos: primero los que nombran la cosa
    (aire, calefón, cerradura) y, entre esos, por la palabra más larga que coincide."""
    t = f" {normalizar(texto or '')} "
    puntaje: dict[str, tuple[bool, int]] = {}
    for rubro, palabras in RUBROS.items():
        hallados = [p for p in palabras if re.search(_patron(p), t)]
        if hallados:
            puntaje[rubro] = max((p not in _SINTOMAS, len(p)) for p in hallados)
    orden = list(RUBROS)
    return sorted(puntaje, key=lambda r: (not puntaje[r][0], -puntaje[r][1], orden.index(r)))


def rubro_en_texto(texto: str | None) -> str | None:
    encontrados = rubros_en_texto(texto)
    return encontrados[0] if encontrados else None


# ---------------------------------------------------------------- base

def listar(conn: Conexion, consorcio_id: str) -> list[dict]:
    orden = {r: n for n, r in enumerate(RUBROS)}
    filas = [dict(f) for f in conn.execute(
        "SELECT id, consorcio_id, rubro, nombre, telefono, notas, creado_por, creado FROM proveedores"
        " WHERE consorcio_id = ? ORDER BY nombre, id", (consorcio_id,)).fetchall()]
    return sorted(filas, key=lambda p: orden.get(p["rubro"], len(orden)))


def obtener(conn: Conexion, consorcio_id: str, proveedor_id: int) -> dict | None:
    f = conn.execute("SELECT * FROM proveedores WHERE id = ? AND consorcio_id = ?",
                     (proveedor_id, consorcio_id)).fetchone()
    return dict(f) if f else None


def del_rubro(conn: Conexion, consorcio_id: str, rubro: str | None) -> list[dict]:
    return [p for p in listar(conn, consorcio_id) if p["rubro"] == rubro] if rubro else []


def _limpio(texto: str | None, n: int) -> str:
    return " ".join((texto or "").split())[:n]


def guardar(conn: Conexion, consorcio_id: str, *, rubro: str, nombre: str, telefono: str, notas: str = "",
            autor: str | None = None, proveedor_id: int | None = None) -> int:
    datos = (rubro, _limpio(nombre, MAX_NOMBRE), _limpio(telefono, MAX_TELEFONO), _limpio(notas, MAX_NOTAS) or None)
    if proveedor_id is None:
        cur = conn.execute(
            "INSERT INTO proveedores (consorcio_id, rubro, nombre, telefono, notas, creado_por)"
            " VALUES (?, ?, ?, ?, ?, ?) RETURNING id", (consorcio_id, *datos, autor))
        return cur.fetchone()["id"]
    conn.execute("UPDATE proveedores SET rubro = ?, nombre = ?, telefono = ?, notas = ? WHERE id = ? AND consorcio_id = ?",
                 (*datos, proveedor_id, consorcio_id))
    return proveedor_id


def quitar(conn: Conexion, consorcio_id: str, proveedor_id: int) -> None:
    conn.execute("DELETE FROM proveedores WHERE id = ? AND consorcio_id = ?", (proveedor_id, consorcio_id))


# ---------------------------------------------------------------- para el bot y el plan

def contacto(p: dict) -> str:
    """"Frío Sur (aire acondicionado): +54 11 5555-1234", con las notas si hay."""
    texto = f"{p['nombre']} ({p['rubro'].lower()}): {p['telefono']}"
    return f"{texto}. {p['notas']}" if p.get("notas") else texto


def telefonos(proveedores: list[dict]) -> set[str]:
    return {re.sub(r"\D", "", p["telefono"]) for p in proveedores}


_PARA = {"Aire acondicionado": "el aire acondicionado", "Plomería": "plomería", "Gas": "el gas",
         "Electricidad": "la electricidad", "Cerrajería": "la cerradura", "Ascensores": "el ascensor",
         "Portero eléctrico": "el portero eléctrico", "Impermeabilización": "la impermeabilización",
         "Albañilería y pintura": "albañilería y pintura", "Vidriería": "los vidrios", "Fumigación": "la fumigación",
         "Electrodomésticos": "los electrodomésticos", "Limpieza": "la limpieza", "Otro": "eso"}


def responder(conn: Conexion, consorcio_id: str, rubro: str | None, texto: str):
    """La respuesta del bot a "¿a quién llamo?": el contacto del rubro, o por qué no lo hay.
    `rubro`: el que eligió el intake (se valida) o, si no hay, el que se lee en el texto."""
    from eliseo import textos
    from eliseo.schemas import MensajeSaliente

    candidatos = [r for r in [rubro_valido(rubro), *rubros_en_texto(texto)] if r]
    if not candidatos:
        return MensajeSaliente(texto=textos.PROVEEDOR_SIN_RUBRO)
    for r in dict.fromkeys(candidatos):
        lista = del_rubro(conn, consorcio_id, r)
        if lista:
            que = _PARA.get(r, r.lower())
            if len(lista) == 1:
                cuerpo = textos.PROVEEDOR_UNO.format(que=que, contacto=contacto(lista[0]))
            else:
                cuerpo = textos.PROVEEDOR_VARIOS.format(que=que, lista="\n".join(f"• {contacto(p)}" for p in lista))
            return MensajeSaliente(texto=f"{cuerpo}\n\n{textos.PROVEEDOR_ACLARACION}")
    return MensajeSaliente(texto=textos.PROVEEDOR_NINGUNO.format(rubro=candidatos[0].lower()),
                           botones=[textos.BOTON_HABLAR])
