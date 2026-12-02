"""`GET /` provisorio: la bandeja llega en la iteración 3 del plan."""
from fastapi import APIRouter, Depends, Request

from eliseo.cuentas import Sesion
from eliseo.web.plantillas import render
from eliseo.web.sesion import sesion_actual

router = APIRouter()


@router.get("/")
def bandeja(request: Request, sesion: Sesion = Depends(sesion_actual)):
    return render(request, "pages/bandeja.html", {"seccion": "bandeja"})
