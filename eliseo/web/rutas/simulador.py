"""Simulador de vecino en modo demo (spec panel-web §4.12, FR-110 a FR-113).

Solo disponible con `ELISEO_DEMO=1`; con cualquier otro valor responde 404.
La conversación vive en memoria del proceso (`app.state.simulador`), indexada por
`(sid, telefono)`, y usa el mismo `runtime.procesar_mensaje` que el bot de Telegram.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.responses import RedirectResponse

from eliseo.cuentas import Sesion
from eliseo.grafo import runtime
from eliseo.panel import servicio
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import Adjunto, MensajeEntrante
from eliseo.web import sesion as ses
from eliseo.web.i18n import _
from eliseo.web.plantillas import modo_demo, render
from eliseo.web.sesion import requiere_edificio, sesion_actual


def _requiere_demo() -> None:
    """FR-110: con `ELISEO_DEMO != "1"`, `/simulador` y sus subrutas responden 404."""
    if not modo_demo():
        raise HTTPException(status_code=404)


router = APIRouter(dependencies=[Depends(_requiere_demo)])


class ConversacionesSimulador:
    """Conversaciones del simulador en memoria del proceso (un solo worker, §7.6, FR-113)."""

    def __init__(self) -> None:
        self._chats: dict[tuple[str, str], list[dict]] = {}
        self._ultimo_vecino: dict[tuple[str, str], str] = {}
        self._ultimo_uso: dict[str, float] = {}

    def _limpiar(self) -> None:
        ahora = time.time()
        vencidos = [s for s, t in self._ultimo_uso.items() if ahora - t > ses.DURACION]
        for sid in vencidos:
            self._ultimo_uso.pop(sid, None)
            for clave in [k for k in self._chats if k[0] == sid]:
                del self._chats[clave]
            for clave in [k for k in self._ultimo_vecino if k[0] == sid]:
                del self._ultimo_vecino[clave]

    def historial(self, sid: str, telefono: str) -> list[dict]:
        self._limpiar()
        self._ultimo_uso[sid] = time.time()
        return self._chats.setdefault((sid, telefono), [])

    def recordar_vecino(self, sid: str, consorcio_id: str, telefono: str) -> None:
        self._limpiar()
        self._ultimo_uso[sid] = time.time()
        self._ultimo_vecino[(sid, consorcio_id)] = telefono

    def vecino_recordado(self, sid: str, consorcio_id: str) -> str | None:
        self._limpiar()
        return self._ultimo_vecino.get((sid, consorcio_id))


def _store(request: Request) -> ConversacionesSimulador:
    return request.app.state.simulador


def _sid(request: Request) -> str:
    return str(request.session.get("sid") or "")


def _enviar_al_runtime(historial: list[dict], telefono: str, texto: str = "", **kw) -> None:
    usuario = f"sim-{telefono}"
    msg = MensajeEntrante(chat_id=usuario, usuario_canal_id=usuario, texto=texto, **kw)
    for salida in runtime.procesar_mensaje(msg):
        historial.append({"variante": "bot", "texto": salida.texto, "botones": list(salida.botones)})


def _iniciar_si_vacio(historial: list[dict], telefono: str) -> None:
    if not historial:
        _enviar_al_runtime(historial, telefono, telefono_compartido=telefono)


def _outbox_vecino(telefono: str) -> list[dict]:
    destino_esperado = f"vecino:{telefono}"
    mensajes: list[dict] = []
    for _id, destino, msg in escritura.outbox_pendientes(get_conn()):
        if destino == destino_esperado:
            mensajes.append({
                "variante": "administracion" if msg.de_la_administracion else "bot",
                "etiqueta": _("De la administración:") if msg.de_la_administracion else None,
                "texto": msg.texto,
            })
    return mensajes


def _elegir_vecino(
    vecinos: list[dict],
    vecino_param: str | None,
    recordado: str | None,
) -> tuple[int, dict]:
    if vecino_param is not None:
        try:
            idx = int(vecino_param)
            if 0 <= idx < len(vecinos):
                return idx, vecinos[idx]
        except ValueError:
            pass
    if recordado:
        for i, v in enumerate(vecinos):
            if v["telefono"] == recordado:
                return i, v
    idx_defecto = next((i for i, v in enumerate(vecinos) if v["unidad"] == "4°B"), 0)
    return idx_defecto, vecinos[idx_defecto]


def _contexto_chat(vecino: dict, historial: list[dict]) -> dict:
    botones = historial[-1]["botones"] if historial else []
    return {
        "vecino_activo": vecino,
        "mensajes": historial,
        "outbox": _outbox_vecino(vecino["telefono"]),
        "botones": botones,
    }


@router.get("/simulador")
def ver_simulador(
    request: Request,
    vecino: str | None = None,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    vecinos = servicio.vecinos(sesion, consorcio_id)
    if not vecinos:
        return render(
            request,
            "pages/simulador.html",
            {"seccion": "simulador", "vecinos": [], "vecino_activo": None},
        )
    store, sid = _store(request), _sid(request)
    idx, elegido = _elegir_vecino(vecinos, vecino, store.vecino_recordado(sid, consorcio_id))
    store.recordar_vecino(sid, consorcio_id, elegido["telefono"])
    historial = store.historial(sid, elegido["telefono"])
    _iniciar_si_vacio(historial, elegido["telefono"])

    opciones = [(str(i), f"{v['unidad']} · {v['nombre']}") for i, v in enumerate(vecinos)]
    ctx = {
        "seccion": "simulador",
        "vecinos": vecinos,
        "opciones_vecinos": opciones,
        "vecino_idx": str(idx),
        **_contexto_chat(elegido, historial),
    }
    return render(request, "pages/simulador.html", ctx)


@router.post("/simulador/mensaje")
async def enviar_mensaje(
    request: Request,
    sesion: Sesion = Depends(sesion_actual),
    consorcio_id: str = Depends(requiere_edificio),
):
    form = await request.form()
    telefono = str(form.get("telefono") or "").strip()
    texto = str(form.get("texto") or "").strip()
    accion = str(form.get("accion") or "").strip()

    vecinos = servicio.vecinos(sesion, consorcio_id)
    elegido = next((v for v in vecinos if v["telefono"] == telefono), None)
    if elegido is None:
        raise HTTPException(status_code=404)

    store, sid = _store(request), _sid(request)
    store.recordar_vecino(sid, consorcio_id, elegido["telefono"])
    historial = store.historial(sid, elegido["telefono"])
    _iniciar_si_vacio(historial, elegido["telefono"])

    if accion == "foto":
        historial.append({"variante": "vecino", "texto": _("(foto)"), "botones": []})
        _enviar_al_runtime(
            historial,
            elegido["telefono"],
            adjuntos=[Adjunto(tipo="foto", file_id=f"sim-{len(historial)}")],
        )
    elif texto:
        historial.append({"variante": "vecino", "texto": texto, "botones": []})
        _enviar_al_runtime(historial, elegido["telefono"], texto=texto)

    if ses.es_htmx(request):
        return render(request, "partials/simulador_chat.html", _contexto_chat(elegido, historial))
    return RedirectResponse("/simulador", status_code=303)
