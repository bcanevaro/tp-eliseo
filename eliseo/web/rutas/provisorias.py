"""Páginas que dependen del edificio y todavía no existen: /documentos (iteración 9). Existe ya
para que FR-009 ("Bienvenida" sin edificios) valga en todas; la iteración 9 la reemplaza por la real
y borra este archivo."""
from fastapi import APIRouter, Depends, Request

from eliseo.cuentas import Sesion
from eliseo.web.i18n import _
from eliseo.web.plantillas import render
from eliseo.web.sesion import requiere_edificio, sesion_actual

router = APIRouter()


def _en_construccion(request: Request, seccion: str, titulo: str):
    return render(request, "pages/en_construccion.html", {"seccion": seccion, "titulo": titulo})


@router.get("/documentos")
def documentos(request: Request, sesion: Sesion = Depends(sesion_actual),
               consorcio_id: str = Depends(requiere_edificio)):
    return _en_construccion(request, "documentos", _("Documentos"))
