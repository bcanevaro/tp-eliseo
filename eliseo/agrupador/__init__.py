"""Agrupador (spec agrupamiento): ¿este reporte es la misma problemática que uno abierto?

Es un LLM step sin autonomía, como el Intake: el código arma los candidatos (mismo consorcio,
mismo tipo, abiertos, dentro de la ventana) y el modelo solo elige uno de ellos o ninguno. Lo
que vuelve se valida acá; si algo falla, el reporte queda independiente (design D1, D5 y D6).

    decision = agrupador.decidir(conn, consorcio_id, "urgencia", texto)
    grupo_id = agrupador.grupo_elegido(decision, "urgencia")   # None = abrir un grupo nuevo

`registrar(...)` hace las dos cosas y además escribe el grupo; es lo que usan los nodos del grafo.
"""
import logging
from datetime import timedelta

from eliseo import config
from eliseo.plataforma import grupos, lectura
from eliseo.plataforma.db import Conexion
from eliseo.prompts import cargar, escapar
from eliseo.schemas import DecisionAgrupado, ReclamoBorrador

log = logging.getLogger(__name__)


def _modelo():
    from eliseo import llm

    try:
        return llm.get_fast_model(timeout=config.agrupador_timeout_s(), componente="agrupador")
    except KeyError:
        return None


def entrada(tipo: str, texto: str, reclamo: ReclamoBorrador | None, candidatos: list[dict]) -> str:
    """El reporte y los candidatos como datos delimitados y escapados. Sin nombres, teléfonos ni
    unidades: el código no se los pasa (spec agrupamiento, contrato del Agrupador)."""
    partes = [f"<tipo>{tipo}</tipo>", f"<reporte_nuevo>{escapar(texto or '(sin texto)')}</reporte_nuevo>"]
    if reclamo is not None:
        partes.append(f"<reclamo_extraido>{escapar(reclamo.model_dump_json(exclude={'fotos'}))}</reclamo_extraido>")
    for c in candidatos:
        partes.append(f'<candidato id="{c["grupo_id"]}" ultimo_reporte="{c["actualizado"]}">'
                      f'{escapar(c["resumen"])}</candidato>')
    return "\n".join(partes)


def _llamar_llm(consorcio_nombre: str, tipo: str, texto: str, reclamo: ReclamoBorrador | None,
                candidatos: list[dict]) -> DecisionAgrupado | None:
    modelo = _modelo()
    if modelo is None:
        return None
    sistema = cargar("agrupador").replace("{consorcio_nombre}", consorcio_nombre)
    estructurado = modelo.with_structured_output(DecisionAgrupado)
    return estructurado.invoke([("system", sistema), ("human", entrada(tipo, texto, reclamo, candidatos))])


def decidir(conn: Conexion, consorcio_id: str, tipo: str, texto: str,
            reclamo: ReclamoBorrador | None = None) -> tuple[DecisionAgrupado | None, list[dict]]:
    """(decisión del modelo o None, candidatos). Sin candidatos no se llama al LLM; cualquier
    error del LLM (caído, timeout, salida inválida) devuelve None."""
    ventana = timedelta(hours=config.ventana_agrupamiento_horas(tipo))
    candidatos = grupos.candidatos(conn, consorcio_id, tipo, ventana)
    if not candidatos:
        return None, []
    try:
        nombre = lectura.consorcio(conn, consorcio_id)["nombre"]
        return _llamar_llm(nombre, tipo, texto, reclamo, candidatos), candidatos
    except Exception as e:  # el agrupamiento nunca rompe ni demora la respuesta al vecino
        log.warning("Agrupador: sin decisión (%s); el reporte queda independiente", e)
        return None, candidatos


def grupo_elegido(decision: DecisionAgrupado | None, tipo: str, candidatos: list[dict]) -> int | None:
    """El grupo al que se suma el reporte, o None (design D4 y D6): un id que no estaba entre los
    candidatos, una confianza bajo el umbral o un reclamo de una unidad no se agrupan."""
    if decision is None or decision.grupo_id is None:
        return None
    if decision.grupo_id not in {c["grupo_id"] for c in candidatos}:
        log.warning("Agrupador: grupo %s fuera de los candidatos; se descarta", decision.grupo_id)
        return None
    if decision.confianza < config.agrupador_umbral():
        return None
    if tipo == "reclamo" and decision.alcance != "comun":
        return None
    return decision.grupo_id


def registrar(conn: Conexion, *, consorcio_id: str, tipo: str, ref_tipo: str, ref_id: int, texto: str,
              telefono: str | None, decision: DecisionAgrupado | None, candidatos: list[dict]) -> tuple[int, bool]:
    """Suma el reporte (ya guardado) al grupo elegido o abre uno nuevo con él como principal.
    Devuelve (grupo_id, se_sumo_a_uno_existente)."""
    elegido = grupo_elegido(decision, tipo, candidatos)
    if elegido is not None:
        grupos.sumar(conn, elegido, ref_tipo, ref_id, telefono=telefono, por="agrupador",
                     confianza=decision.confianza, motivo=decision.motivo)
        return elegido, True
    alcance = decision.alcance if decision is not None and tipo == "reclamo" else None
    grupo_id = grupos.crear(conn, consorcio_id, tipo, texto, alcance)
    grupos.sumar(conn, grupo_id, ref_tipo, ref_id, telefono=telefono, por="inicio")
    return grupo_id, False
