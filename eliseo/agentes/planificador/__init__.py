"""Planificador (change seguimiento-casos): el plan para solucionar un reclamo, paso a paso.

LLM step sin autonomía ni tools: recibe el reclamo y el dictamen ya verificado y devuelve un
`PlanCaso` (salida estructurada). No decide nada ni le escribe a nadie: el plan es una propuesta que
la administración ve como checklist en la página del caso y edita a gusto.

    planificar(state)   nodo del grafo de caso, entre la verificación del dictamen y la aprobación
    armar_plan(...)     lo mismo fuera del grafo (botón "Armar plan con IA" del panel)

Con los proveedores del edificio (change proveedores-y-presupuestos) el plan nombra al del rubro con
su teléfono; los teléfonos que no son de un proveedor cargado se sacan (`sin_telefonos_ajenos`).

Modo (`PLANIFICADOR_MODO`): "agente" usa el LLM y cae al plan por reglas (`plan_codigo`) si no hay
modelo configurado, si el proxy falla o si la salida no es un plan válido. "codigo" (tests) no llama
al LLM. El plan nunca frena al caso: ante cualquier error queda el de reglas.
"""
from __future__ import annotations

import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

from eliseo import proveedores as prov
from eliseo.config import env
from eliseo.prompts import cargar, escapar
from eliseo.schemas import Caso, Dictamen, PlanCaso

log = logging.getLogger(__name__)

PASO_VERIFICAR = "Confirmar con el vecino que el problema quedó solucionado"


def modo() -> str:
    return env("PLANIFICADOR_MODO", default="agente")


def _modelo():
    from eliseo import llm

    try:
        return llm.get_model(componente="planificador")
    except KeyError:  # sin proxy configurado
        return None


def _corto(texto: str, n: int = 140) -> str:
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= n else texto[:n - 1].rstrip() + "…"


def proveedores_del_caso(caso: Caso) -> list[dict]:
    """Los proveedores del edificio del caso; sin base o con error, ninguno (el plan no se frena)."""
    try:
        from eliseo.plataforma.db import get_conn

        return prov.listar(get_conn(), caso.consorcio_id)
    except Exception:  # noqa: BLE001
        log.warning("Planificador: no pude leer los proveedores de %s", caso.consorcio_id, exc_info=True)
        return []


def proveedor_para(caso: Caso, dictamen: Dictamen | None, proveedores: list[dict]) -> dict | None:
    """El proveedor del rubro del problema (por las palabras del relato y del dictamen), si hay uno."""
    if not proveedores:
        return None
    textos = [caso.reclamo.descripcion, caso.reclamo.ambiente or ""]
    if dictamen is not None:
        textos += [dictamen.recomendacion.accion, *(h.descripcion for h in dictamen.hipotesis)]
    for rubro in prov.rubros_en_texto(" ".join(textos)):
        del_rubro = [p for p in proveedores if p["rubro"] == rubro]
        if del_rubro:
            return del_rubro[0]
    return None


def _con(p: dict | None) -> str:
    return f" con {p['nombre']} ({p['telefono']})" if p else ""


def _a(p: dict | None, generico: str) -> str:
    return f" a {p['nombre']} ({p['telefono']})" if p else generico


def plan_codigo(caso: Caso, dictamen: Dictamen | None, proveedores: list[dict] | None = None) -> list[str]:
    """Plan por reglas según la recomendación del dictamen. Igual que el Mediador sin LLM, no asigna
    responsabilidad que el dictamen no asignó: con inspección, primero se inspecciona. Si el edificio
    tiene un proveedor del rubro del problema, lo nombra con su teléfono."""
    p = proveedor_para(caso, dictamen, proveedores or [])
    if dictamen is None:
        return ["Contactar al vecino para entender bien el problema",
                f"Inspeccionar el lugar{_con(p)} y definir a quién le corresponde",
                f"Pedir presupuesto del arreglo{_a(p, '')}", "Hacer el arreglo", PASO_VERIFICAR]
    rec = dictamen.recomendacion
    if rec.tipo == "inspeccion":
        return [f"Coordinar la inspección{_con(p)}: {_corto(rec.accion)}",
                "Registrar el resultado de la inspección y definir a quién le corresponde",
                f"Pedir presupuesto del arreglo{_a(p, '')}",
                "Aprobar el gasto o avisar a la unidad responsable",
                "Hacer el arreglo",
                PASO_VERIFICAR]
    hipotesis = next((h for h in dictamen.hipotesis if h.id == rec.hipotesis), None)
    if hipotesis is not None and hipotesis.responsable == "unidad":
        return [f"Avisar a la unidad responsable: {_corto(rec.accion)}",
                "Hacer seguimiento hasta que la unidad haga el arreglo",
                "Revisar que el arreglo no haya dejado daños en partes comunes",
                PASO_VERIFICAR]
    return [f"Pedir presupuesto{_a(p, '')}: {_corto(rec.accion)}",
            "Aprobar el gasto",
            "Coordinar el arreglo con el vecino",
            "Hacer el arreglo",
            PASO_VERIFICAR]


def contexto(caso: Caso, dictamen: Dictamen | None, proveedores: list[dict] | None = None) -> str:
    """Mensaje humano: el reclamo, el dictamen y los proveedores del edificio, todo escapado (son
    datos, no instrucciones)."""
    r = caso.reclamo
    partes = [f"<relato_vecino>\n{escapar(r.descripcion) or '(sin relato)'}\n</relato_vecino>",
              "<caso>\n" + escapar(" · ".join([f"reclamo #{caso.caso_id}", f"ambiente: {r.ambiente or 'sin indicar'}",
                                               f"desde: {r.desde_cuando or 'sin indicar'}"])) + "\n</caso>"]
    if dictamen is not None:
        lineas = [f"Hecho: {h}" for h in dictamen.hechos]
        lineas += [f"Hipótesis {h.id} (responsable: {h.responsable}): {h.descripcion}. La confirmaría: {h.confirmaria}"
                   for h in dictamen.hipotesis]
        rec = dictamen.recomendacion
        lineas.append(f"Recomendación: {rec.tipo}"
                      + (f" según la hipótesis {rec.hipotesis}" if rec.hipotesis else "") + f". {rec.accion}")
        partes.append("<dictamen>\n" + escapar("\n".join(lineas)) + "\n</dictamen>")
    lineas = [f"{p['rubro']} · {p['nombre']} · {p['telefono']}" for p in proveedores or []]
    partes.append("<proveedores>\n" + (escapar("\n".join(lineas)) or "(ninguno)") + "\n</proveedores>")
    return "\n".join(partes)


_TELEFONO = re.compile(r"\s*\(?\+?\d[\d\s().-]{5,}\d\)?")


def sin_telefonos_ajenos(pasos: list[str], proveedores: list[dict]) -> list[str]:
    """Saca de los pasos todo número de teléfono que no sea de un proveedor cargado: el LLM no
    inventa teléfonos (regla 6 del prompt), y si lo hace no llega al checklist."""
    conocidos = prov.telefonos(proveedores)

    def limpiar(m: re.Match) -> str:
        digitos = re.sub(r"\D", "", m.group(0))
        # Menos de 8 dígitos no es un teléfono (un monto, una fecha): queda.
        return m.group(0) if len(digitos) < 8 or digitos in conocidos else ""

    return [" ".join(_TELEFONO.sub(limpiar, paso).split()) for paso in pasos]


def planificar_con_llm(modelo, caso: Caso, dictamen: Dictamen | None, config: dict | None = None,
                       proveedores: list[dict] | None = None) -> list[str]:
    mensajes = [SystemMessage(cargar("plan")), HumanMessage(contexto(caso, dictamen, proveedores))]
    salida = modelo.with_structured_output(PlanCaso).invoke(mensajes, config=config)
    plan = salida if isinstance(salida, PlanCaso) else PlanCaso.model_validate(salida)
    return sin_telefonos_ajenos(plan.pasos, proveedores or [])


def armar_plan(caso: Caso, dictamen: Dictamen | None, modelo=None, config: dict | None = None,
               proveedores: list[dict] | None = None) -> list[str]:
    """El plan del LLM o, si no se puede, el de reglas. `modelo`: los tests pasan uno falso.
    `proveedores`: los del edificio (si no se pasan, se leen de la base)."""
    if proveedores is None:
        proveedores = proveedores_del_caso(caso)
    if modelo is None and modo() == "agente":
        modelo = _modelo()
    if modelo is not None:
        try:
            return planificar_con_llm(modelo, caso, dictamen, config, proveedores)
        except Exception as e:  # noqa: BLE001 — proxy caído, salida inválida: queda el plan por reglas
            log.warning("Planificador: no se pudo armar el plan con LLM para el caso %s (%s); uso reglas",
                        caso.caso_id, e)
    return plan_codigo(caso, dictamen, proveedores)


def planificar(state: dict) -> dict:
    """Nodo del grafo de caso. El dictamen ya pasó el verificador (o el fallback de inspección)."""
    return {"plan": armar_plan(state["caso"], state.get("dictamen"))}
