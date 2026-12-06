"""Textos e idioma de la capa web (spec panel-web, BR-030 y BR-031).

Un único locale, `es_AR`. Los textos salen del catálogo `locales/es_AR/LC_MESSAGES/messages.po`;
el `.mo` lo compila `compilar_catalogo()` al arrancar la app (`crear_app`), así nunca queda viejo.

Mantener el catálogo (después de agregar o cambiar textos en plantillas o en `eliseo/web/*.py`):

    .venv/bin/python -m eliseo.web.i18n

extrae los mensajes con `pybabel extract` (según `babel.cfg`), actualiza el `.po` y completa cada
`msgstr` vacío con su `msgid` (en `es_AR` el texto fuente ya es el texto final).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from babel.dates import format_date, format_datetime, format_timedelta
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po
from babel.numbers import format_decimal
from babel.support import NullTranslations, Translations

LOCALE = "es_AR"
ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
DIR_LOCALES = Path(__file__).resolve().parent / "locales"
PO = DIR_LOCALES / LOCALE / "LC_MESSAGES" / "messages.po"
MO = PO.with_suffix(".mo")
POT = DIR_LOCALES / "messages.pot"
RAIZ = Path(__file__).resolve().parents[2]

_traducciones: NullTranslations = NullTranslations()


def compilar_catalogo() -> None:
    """Compila `messages.po` a `messages.mo` (lo llama `crear_app` al arrancar)."""
    with PO.open("rb") as f:
        catalogo = read_po(f, locale=LOCALE)
    with MO.open("wb") as f:
        write_mo(f, catalogo)


def cargar() -> NullTranslations:
    """Carga el catálogo compilado; desde acá `_` y `ngettext` traducen con él."""
    global _traducciones
    _traducciones = Translations.load(str(DIR_LOCALES), locales=[LOCALE], domain="messages")
    return _traducciones


def traducciones() -> NullTranslations:
    return _traducciones


def _(mensaje: str, **variables) -> str:
    texto = _traducciones.gettext(mensaje)
    return texto % variables if variables else texto


def ngettext(singular: str, plural: str, n: int, **variables) -> str:
    texto = _traducciones.ngettext(singular, plural, n)
    return texto % {"num": n, **variables}


def lang() -> str:
    """El valor de `<html lang>`: `es_AR` → `es-AR`."""
    return LOCALE.replace("_", "-")


# ------------------------------------------------------------------ formatos (filtros de Jinja)

def _a_datetime(valor) -> datetime | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        d = valor
    elif isinstance(valor, date):
        d = datetime(valor.year, valor.month, valor.day)
    else:
        d = datetime.fromisoformat(str(valor).strip().replace("Z", "+00:00"))
    # Con zona: se muestra en la hora de Buenos Aires. Sin zona: tal cual llega.
    return d.astimezone(ZONA).replace(tzinfo=None) if d.tzinfo else d


def fecha(valor) -> str:
    """`2026-11-24T16:02` → `24/11/2026`."""
    d = _a_datetime(valor)
    return format_date(d, "dd/MM/yyyy", locale=LOCALE) if d else ""


def fecha_hora(valor) -> str:
    """`2026-11-24T16:02` → `24/11/2026 16:02`."""
    d = _a_datetime(valor)
    return format_datetime(d, "dd/MM/yyyy HH:mm", locale=LOCALE) if d else ""


def hace(valor, ahora: datetime | None = None) -> str:
    """Tiempo relativo corto: `hace 6 min`. Un valor sin zona se toma como UTC (así lo guarda la base)."""
    if valor is None or valor == "":
        return ""
    d = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor).strip().replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    ahora = ahora or datetime.now(timezone.utc)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=timezone.utc)
    delta: timedelta = d - ahora
    return format_timedelta(delta, add_direction=True, format="short", locale=LOCALE)


def decimal4(valor) -> str:
    """Coeficientes con coma y 4 decimales: `0.085` → `0,0850`."""
    if valor is None or valor == "":
        return ""
    return format_decimal(Decimal(str(valor)), format="0.0000", locale=LOCALE)


MONEDA = "US$\u00a0"  # con espacio que no se corta: el símbolo no queda solo al final de una línea


def usd(valor, decimales: int | None = None) -> str:
    """Costos en dólares con coma decimal (Consumo de IA): `0.01234` → `US$ 0,0123`, `12.5` →
    `US$ 12,50`. Montos chicos con 4 decimales; uno positivo menor que 0,0001 → `< US$ 0,0001`.
    `decimales=2` fija dos decimales (precios de lista, el supuesto del plan de negocio)."""
    if valor is None or valor == "":
        return "—"
    numero = Decimal(str(valor))
    if decimales == 2:
        return MONEDA + format_decimal(numero, format="#,##0.00", locale=LOCALE)
    if 0 < numero < Decimal("0.0001"):
        return "< " + MONEDA + format_decimal(Decimal("0.0001"), format="0.0000", locale=LOCALE)
    patron = "#,##0.00" if numero >= 1 or numero == 0 else "0.0000"
    return MONEDA + format_decimal(numero, format=patron, locale=LOCALE)


def entero(valor) -> str:
    """Cantidades con separador de miles: `12345` → `12.345`."""
    if valor is None or valor == "":
        return "—"
    return format_decimal(int(valor), format="#,##0", locale=LOCALE)


def porcentaje(valor) -> str:
    """Un porcentaje de 0 a 100 con hasta un decimal: `12.34` → `12,3 %`."""
    if valor is None or valor == "":
        return "—"
    return format_decimal(round(Decimal(str(valor)), 1), format="#,##0.#", locale=LOCALE) + " %"


FILTROS = {"fecha": fecha, "fecha_hora": fecha_hora, "hace": hace, "decimal4": decimal4, "usd": usd,
           "entero": entero, "porcentaje": porcentaje}


# ------------------------------------------------------------------ mantenimiento del catálogo

def actualizar_catalogo() -> int:
    """Extrae, actualiza el `.po` y completa los `msgstr` vacíos. Devuelve cuántos mensajes tiene."""
    from babel.messages.frontend import CommandLineInterface

    CommandLineInterface().run(["pybabel", "-q", "extract", "-F", str(RAIZ / "babel.cfg"),
                                "-k", "_", "-k", "ngettext:1,2", "--no-location", "--sort-output",
                                "-o", str(POT), str(RAIZ)])
    if PO.exists():
        CommandLineInterface().run(["pybabel", "-q", "update", "-i", str(POT), "-d", str(DIR_LOCALES),
                                    "-l", LOCALE, "--no-fuzzy-matching", "--ignore-obsolete"])
    else:
        CommandLineInterface().run(["pybabel", "-q", "init", "-i", str(POT), "-d", str(DIR_LOCALES),
                                    "-l", LOCALE])
    with PO.open("rb") as f:
        catalogo = read_po(f, locale=LOCALE)
    for m in catalogo:
        if not m.id:
            continue
        if isinstance(m.id, tuple):
            if not any(m.string):
                m.string = (m.id[0], m.id[1])
        elif not m.string:
            m.string = m.id
        m.flags.discard("fuzzy")
    with PO.open("wb") as f:
        write_po(f, catalogo, omit_header=False, sort_output=True, ignore_obsolete=True, width=100)
    return len([m for m in catalogo if m.id])


if __name__ == "__main__":
    print(f"{actualizar_catalogo()} mensajes en {PO.relative_to(RAIZ)}")
