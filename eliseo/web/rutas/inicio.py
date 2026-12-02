"""`GET /` provisorio: la bandeja llega en la iteración 3 del plan. Ya depende del edificio
(FR-009: sin edificios, "Bienvenida")."""
from fastapi import APIRouter, Depends, Request

from eliseo.cuentas import Sesion
from eliseo.web.plantillas import render
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()


@router.get("/")
def bandeja(request: Request, sesion: Sesion = Depends(sesion_actual), consorcio_id: str = Depends(requiere_edificio)):
    return render(request, "pages/bandeja.html", {"seccion": "bandeja"})
