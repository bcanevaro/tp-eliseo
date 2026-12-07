"""Reglamentos, actas y otros documentos en PDF (change documentos-pdf): del PDF al formato del corpus.

Las administraciones tienen el reglamento de copropiedad y las actas en PDF, no en el Markdown del corpus
(`## REG-<n> · <título>`). Este módulo saca el texto del PDF y lo parte por artículos o por puntos del
orden del día **sin LLM**: los agentes citan ese texto palabra por palabra y el verificador lo compara
con la respuesta, así que no puede pasar por un modelo que lo resuma o lo reescriba. El resultado se
valida y se muestra en la vista previa del panel igual que un Markdown subido a mano.

Reconoce los encabezados más comunes de los reglamentos argentinos:
"ARTÍCULO 1°:", "Artículo 12.", "Art. 3 -", "ARTICULO PRIMERO:", "Artículo décimo quinto".
Y en las actas: "Punto 1:", "1) …", "1. …", "PRIMERO: …", "Primer punto del orden del día: …".
"""
from __future__ import annotations

import io
import re
import unicodedata
from datetime import date

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_UNIDADES = {"primero": 1, "primer": 1, "segundo": 2, "tercero": 3, "tercer": 3, "cuarto": 4, "quinto": 5,
             "sexto": 6, "septimo": 7, "setimo": 7, "octavo": 8, "noveno": 9}
_DECENAS = {"decimo": 10, "vigesimo": 20, "trigesimo": 30, "cuadragesimo": 40, "quincuagesimo": 50,
            "sexagesimo": 60, "septuagesimo": 70, "octogesimo": 80, "nonagesimo": 90}
_ESPECIALES = {"undecimo": 11, "duodecimo": 12, "centesimo": 100}
MAX_TITULO = 70
MAX_PAGINAS = 200


class ErrorPdf(ValueError):
    """El PDF no se puede usar; el mensaje es para mostrárselo a la administración."""


def es_pdf(contenido: bytes) -> bool:
    return contenido[:5] == b"%PDF-"


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").lower()


def texto(contenido: bytes) -> str:
    """El texto del PDF, página por página. ErrorPdf si está dañado, protegido o es una imagen escaneada."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        lector = PdfReader(io.BytesIO(contenido))
        if lector.is_encrypted:
            raise ErrorPdf("El PDF tiene contraseña. Subí una copia sin protección.")
        if len(lector.pages) > MAX_PAGINAS:
            raise ErrorPdf(f"El PDF tiene más de {MAX_PAGINAS} páginas.")
        paginas = [p.extract_text() or "" for p in lector.pages]
    except ErrorPdf:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as e:
        raise ErrorPdf("No se pudo leer el PDF: puede estar dañado. Probá exportarlo de nuevo.") from e
    salida = "\n".join(paginas)
    if len(re.sub(r"\s", "", salida)) < 40:
        raise ErrorPdf("El PDF no tiene texto seleccionable (parece una imagen escaneada). Pasalo por un "
                       "reconocimiento de texto (OCR) o subí el documento en Markdown.")
    return salida


# ------------------------------------------------------------------ números

def ordinal(palabras: str) -> int | None:
    """'primero' → 1, 'décimo quinto' → 15, 'vigésimo' → 20, 'undécimo' → 11; None si no es un ordinal."""
    partes = _sin_tildes(palabras).replace("-", " ").split()
    if not partes:
        return None
    total, usadas = 0, 0
    if partes[0] in _ESPECIALES:
        return _ESPECIALES[partes[0]] if len(partes) == 1 else None
    if partes[0] in _DECENAS:
        total, usadas = _DECENAS[partes[0]], 1
    if usadas < len(partes) and partes[usadas] in _UNIDADES:
        total, usadas = total + _UNIDADES[partes[usadas]], usadas + 1
    return total if total and usadas == len(partes) else None


def _numero(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    return ordinal(token)


# ------------------------------------------------------------------ fecha

_FECHA_NUM = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")
_FECHA_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_FECHA_LARGA = re.compile(r"\b(\d{1,2})\s*(?:\(\w+\)\s*)?(?:d[ií]as?\s+)?(?:del?\s+)?(?:mes\s+de\s+)?"
                          r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|"
                          r"noviembre|diciembre)\s+(?:del?\s+(?:a[ñn]o\s+)?)?(\d{4})\b", re.I)


def fecha(texto_doc: str) -> str | None:
    """La primera fecha que aparece en el documento (AAAA-MM-DD), o None."""
    candidatas: list[tuple[int, date]] = []
    for m in _FECHA_LARGA.finditer(texto_doc):
        candidatas.append((m.start(), _fecha_o_none(int(m.group(3)), MESES[_sin_tildes(m.group(2))], int(m.group(1)))))
    for m in _FECHA_NUM.finditer(texto_doc):
        candidatas.append((m.start(), _fecha_o_none(int(m.group(3)), int(m.group(2)), int(m.group(1)))))
    for m in _FECHA_ISO.finditer(texto_doc):
        candidatas.append((m.start(), _fecha_o_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))))
    validas = sorted((pos, f) for pos, f in candidatas if f)
    return f"{validas[0][1]:%Y-%m-%d}" if validas else None


def _fecha_o_none(anio: int, mes: int, dia: int) -> date | None:
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


# ------------------------------------------------------------------ partir en secciones

_ORDINALES = (r"(?:(?:d[ée]cimo|vig[ée]simo|trig[ée]simo|cuadrag[ée]simo|quincuag[ée]simo|sexag[ée]simo|"
              r"septuag[ée]simo|octog[ée]simo|nonag[ée]simo)(?:\s+(?:primero|segundo|tercero|cuarto|quinto|"
              r"sexto|s[ée]ptimo|octavo|noveno))?|und[ée]cimo|duod[ée]cimo|primero|segundo|tercero|cuarto|"
              r"quinto|sexto|s[ée]ptimo|octavo|noveno|cent[ée]simo)")
_ARTICULO = re.compile(rf"^\s*art(?:[íi]culo|\.)?\s*(\d+|{_ORDINALES})\s*(?:[°ºo]|bis)?\s*[:.\-–—)]*\s*(.*)$", re.I)
_PUNTO_EXPLICITO = re.compile(rf"^\s*(?:(?:punto|tema)\s*(?:n[°ºo.]\s*)?(\d+|{_ORDINALES})|"
                              rf"({_ORDINALES})\s*(?:punto(?:\s+del\s+orden\s+del\s+d[ií]a)?)?\s*[:.\-–—])"
                              rf"\s*[:.\-–—)]*\s*(.*)$", re.I)
_PUNTO_NUMERADO = re.compile(r"^\s*(\d{1,2})\s*[)\.\-–—]\s*(.*)$")


def _limpiar(lineas: list[str]) -> str:
    """Une las líneas cortadas por el ancho de página y saca los guiones de corte de palabra."""
    texto_sec = "\n".join(l.rstrip() for l in lineas).strip()
    texto_sec = re.sub(r"(\w)-\n(\w)", r"\1\2", texto_sec)
    parrafos = [" ".join(p.split()) for p in re.split(r"\n\s*\n", texto_sec)]
    return "\n\n".join(p for p in parrafos if p)


def _titulo(resto: str, lineas: list[str]) -> tuple[str, str]:
    """El título y el texto de la sección. El texto va siempre entero (es lo que se cita). El título es
    el del encabezado si trae uno corto ("OBJETO.", "Partes comunes:"); si no, las primeras palabras."""
    resto = " ".join(resto.split())
    texto_sec = _limpiar([resto, *lineas])
    m = re.match(r"^([^.:;]{3,%d})[.:]" % MAX_TITULO, resto)
    if m and len(m.group(1).split()) <= 6:
        titulo = m.group(1).strip()
    else:
        palabras = " ".join(texto_sec.split()).split(" ")
        titulo = " ".join(palabras[:8])
        if len(palabras) > 8 or len(titulo) > MAX_TITULO:
            titulo = titulo[:MAX_TITULO].rsplit(" ", 1)[0] + "…"
    titulo = titulo.rstrip(".,;:")
    if titulo.isupper():
        titulo = titulo.capitalize()
    return titulo, texto_sec


def _partir(patron: re.Pattern, texto_doc: str) -> list[tuple[int, str, list[str]]]:
    salida: list[tuple[int, str, list[str]]] = []
    for linea in texto_doc.replace("\r\n", "\n").split("\n"):
        m = patron.match(linea)
        numero = None
        if m:
            grupos = [g for g in m.groups()[:-1] if g]
            numero = _numero(grupos[0]) if grupos else None
        # Un número que retrocede o salta mucho es una lista dentro del texto, no una sección nueva.
        esperado = salida[-1][0] + 1 if salida else None
        if numero and ((esperado is None and numero <= 3) or (esperado is not None and esperado <= numero <= esperado + 2)):
            salida.append((numero, m.groups()[-1] or "", []))
        elif salida:
            salida[-1][2].append(linea)
    return salida


def secciones(tipo: str, texto_doc: str) -> list[tuple[int, str, str]]:
    """(número, título, texto) de cada artículo (Reglamento) o punto (Acta), en orden. En un acta se
    prueban primero los encabezados explícitos ("Punto 1", "PRIMERO:") y, si no hay, la numeración
    "1)" o "1."; así una lista numerada dentro de un punto no se toma por un punto nuevo."""
    if tipo == "Reglamento":
        crudas = _partir(_ARTICULO, texto_doc)
    elif tipo == "Otro":
        crudas = _por_tamano(texto_doc)
    else:
        crudas = _partir(_PUNTO_EXPLICITO, texto_doc) or _partir(_PUNTO_NUMERADO, texto_doc)
    resultado = []
    for numero, resto, lineas in crudas:
        titulo, cuerpo = _titulo(resto, lineas)
        resultado.append((numero, titulo, cuerpo))
    return resultado


TAMANO_SECCION = 1500  # caracteres por sección de un documento sin numeración (tipo Otro)
MAX_SECCION = 3000


def _por_tamano(texto_doc: str) -> list[tuple[int, str, list[str]]]:
    """Otro documento (un instructivo, un aviso) no tiene artículos ni puntos: se parte en secciones de
    ~TAMANO_SECCION caracteres, cortando al final de una oración y nunca por encima de MAX_SECCION."""
    salida: list[tuple[int, str, list[str]]] = []
    actual: list[str] = []
    largo = 0
    for linea in texto_doc.replace("\r\n", "\n").split("\n"):
        if not actual and not linea.strip():
            continue
        actual.append(linea)
        largo += len(linea) + 1
        if (largo >= TAMANO_SECCION and linea.rstrip().endswith((".", ":", ";"))) or largo >= MAX_SECCION:
            salida.append((len(salida) + 1, actual[0], actual[1:]))
            actual, largo = [], 0
    if any(l.strip() for l in actual):
        salida.append((len(salida) + 1, actual[0], actual[1:]))
    return salida


def codigo(nombre: str | None) -> str:
    """El código DOC-<CÓDIGO> de otro documento a partir del nombre del archivo:
    "Instructivo registro (2024).pdf" → "INSTRUCTIVO-REGISTRO-2024"."""
    base = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", nombre or "")
    partes = re.findall(r"[A-Z0-9]+", _sin_tildes(base).upper())
    resultado = "-".join(partes)[:30].strip("-")
    return resultado or "DOCUMENTO"


def a_markdown(tipo: str, texto_doc: str, *, fecha_doc: str | None = None, titulo_doc: str | None = None) -> str:
    """El documento en el formato del corpus. `fecha_doc` (AAAA-MM-DD) pisa la que se detecta en el texto.
    `titulo_doc` es el nombre del archivo en un documento de tipo Otro (de ahí sale su código).
    ErrorPdf si no se encuentra ningún artículo o punto."""
    partes = secciones(tipo, texto_doc)
    if not partes:
        que = "artículos («Artículo 1°», «Art. 2», «ARTÍCULO PRIMERO»)" if tipo == "Reglamento" else \
            "puntos del orden del día («Punto 1», «1)», «PRIMERO:»)"
        raise ErrorPdf(f"No encontré {que} en el PDF. Si el documento usa otro formato, subilo en Markdown "
                       "(descargá la plantilla).")
    cuando = fecha_doc or fecha(texto_doc)
    if tipo == "Otro":
        nombre = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", titulo_doc or "") or "Documento"
        prefijo = f"DOC-{codigo(titulo_doc)}"
    else:
        nombre = titulo_doc or ("Reglamento de Copropiedad" if tipo == "Reglamento" else "Acta de Asamblea")
        prefijo = "REG" if tipo == "Reglamento" else f"ACTA-{cuando or 'AAAA-MM-DD'}"
    lineas = [f"# {nombre}", ""]
    if cuando:
        lineas += [f"<!-- fecha: {cuando} -->", ""]
    for numero, titulo, cuerpo in partes:
        ref = f"REG-{numero}" if tipo == "Reglamento" else f"{prefijo}#{numero}"
        lineas += [f"## {ref} · {titulo.replace('·', '-')}", cuerpo, ""]
    return "\n".join(lineas)
