"""Registro de nodos reemplazables: el único archivo que tocás para enchufar tu implementación.

Para reemplazar un stub, cambiá su línea por tu función, p. ej.:

    from eliseo.agentes.documental import nodos as documental
    ...
    "documental": documental.documental,

La función tiene que respetar el mismo contrato que el stub (ver eliseo/grafo/stubs.py).
La estructura del grafo (qué nodo sigue a cuál) vive en conversacion.py y caso.py.
"""
from eliseo import ejecucion
from eliseo.agentes.documental import nodos as documental
from eliseo.agentes.gastos import nodos as gastos
from eliseo.agentes.mediador import nodos as mediador
from eliseo.agentes import planificador
from eliseo.intake import intake
from eliseo.grafo import stubs

NODOS_CONVERSACION = {
    # canal-telegram-intake
    "intake": intake,
    "completar_datos": stubs.completar_datos,  # código puro: pide de a un dato lo que falta
    # agente-documental
    "documental": documental.documental,
    "verificar_consulta": documental.verificar_consulta,
    "responder_reglamento": documental.responder_reglamento,
    # agente-gastos
    "gastos": gastos.gastos,
    "responder_gastos": gastos.responder_gastos,
    # panel-admin-ejecucion
    "avisar_urgencia": ejecucion.avisar_urgencia,
    "derivar_sin_fuente": ejecucion.derivar_sin_fuente,
    "hablar_con_admin": ejecucion.hablar_con_admin,
}

NODOS_CASO = {
    # agente-documental
    "documental_caso": documental.documental_caso,
    # flujo-reclamo-mediador
    "precedentes": mediador.precedentes,
    "mediador": mediador.mediador,
    "verificar_dictamen": mediador.verificar_dictamen,
    # seguimiento-casos
    "planificar": planificador.planificar,
    # panel-admin-ejecucion
    "ejecucion": ejecucion.ejecucion,
    "rechazo": ejecucion.rechazo,
}
