"""Navegación compartida entre pantallas (presentación pura)."""
from __future__ import annotations

from eliseo.web.i18n import _


def subnav_edificio(consorcio_id: str) -> list[dict]:
    """Las secciones de un edificio: ficha, vecinos, expensas, comunicados y documentos."""
    return [
        {"id": "datos", "texto": _("Datos y unidades"), "href": f"/edificios/{consorcio_id}"},
        {"id": "vecinos", "texto": _("Vecinos"), "href": f"/edificios/{consorcio_id}/vecinos"},
        {"id": "expensas", "texto": _("Expensas"), "href": f"/edificios/{consorcio_id}/expensas"},
        {"id": "comunicados", "texto": _("Comunicados"), "href": f"/edificios/{consorcio_id}/comunicados"},
        {"id": "documentos", "texto": _("Documentos"), "href": f"/edificios/{consorcio_id}/documentos"},
    ]
