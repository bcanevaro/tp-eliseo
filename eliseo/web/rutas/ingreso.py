"""Ingreso y salida (FR-001 a FR-004)."""
from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import RedirectResponse, Response

from eliseo import cuentas
from eliseo.web import sesion as ses
from eliseo.web.i18n import _
from eliseo.web.plantillas import render

router = APIRouter()


def _formulario(request: Request, email: str = "", error: str | None = None):
    return render(request, "pages/ingreso.html", {"email": email, "error": error})


@router.get("/ingreso")
def ver_ingreso(request: Request):
    if ses.sesion_opcional(request):
        return RedirectResponse("/", status_code=303)
    return _formulario(request)


@router.post("/ingreso")
async def ingresar(request: Request):
    form = await request.form()
    email = str(form.get("email") or "")
    password = str(form.get("password") or "")
    sesion = await run_in_threadpool(cuentas.autenticar, email, password)
    if sesion is None:
        # FR-003: mismo texto para email y contraseña, conserva el email, sin sesión.
        return _formulario(request, email=email.strip(), error=_("Email o contraseña incorrectos"))
    ses.iniciar(request, sesion)
    return RedirectResponse("/", status_code=303)


@router.post("/salir")
def salir(request: Request):
    ses.cerrar(request)
    if ses.es_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": "/ingreso"})
    return RedirectResponse("/ingreso", status_code=303)
