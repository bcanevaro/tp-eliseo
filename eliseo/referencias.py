"""El vecino pide ver una fuente que le citaron ("¿Qué dice el REG-15?", "mostrame el artículo 13",
"¿qué dice esa fuente?"): se le muestra el texto tal como está en el reglamento o el acta.

Lo resuelve el código, sin LLM: el texto sale del corpus del consorcio y no se reescribe."""
import re

from eliseo.corpus import Corpus, Documento
from eliseo.formato import normalizar

MAX_CARACTERES = 3000
MAX_REFERENCIAS = 3

_REF = re.compile(r"\b(REG-\d+|ACTA-\d{4}-\d{2}-\d{2}(?:#\d+)?|DOC-[A-Z0-9]+(?:-[A-Z0-9]+)*(?:#\d+)?)(?![\w-])",
                  re.IGNORECASE)
_ARTICULO = re.compile(r"\bart(?:iculo|\.)?\s*(?:n[°º]?\s*)?(\d{1,3})\b")
# "¿Qué dice esa fuente?", "mostrame ese artículo": habla de lo último que citó Eliseo.
_ESA_FUENTE = re.compile(r"\b(esa|esas|la|las|ese|esos|el|los)\s+(fuente|fuentes|articulo|articulos|norma|normas|"
                         r"cita|citas|referencia|referencias)\b")
_PIDE_VER = re.compile(r"\b(que dice|que dicen|mostrame|mostra|muestrame|pasame|leeme|copiame|ver|quiero ver|"
                       r"texto|dice exactamente|que establece|leer)\b")

NO_ENCONTRADA = "No encuentro el {ref} en el reglamento ni en las actas de tu edificio. ¿Lo escribiste bien?"


def pedidas(texto: str, citadas_antes: list[str]) -> list[str]:
    """Las referencias que el vecino pide ver, en el formato del corpus, o [] si no pide ninguna."""
    if not texto:
        return []
    refs = [m.group(1).upper() for m in _REF.finditer(texto)]
    t = normalizar(texto)
    if _PIDE_VER.search(t):
        refs += [f"REG-{n}" for n in _ARTICULO.findall(t)]
        if not refs and _ESA_FUENTE.search(t):
            refs = citadas_antes
    vistas: list[str] = []
    for r in refs:
        if r not in vistas:
            vistas.append(r)
    return vistas[:MAX_REFERENCIAS]


def citadas_en(textos: list[str]) -> list[str]:
    """Las referencias del último mensaje de Eliseo que citó alguna."""
    for texto in reversed(textos):
        refs = [m.group(1).upper() for m in _REF.finditer(texto or "")]
        if refs:
            return refs
    return []


def _recortar(texto: str) -> str:
    return texto if len(texto) <= MAX_CARACTERES else texto[:MAX_CARACTERES].rsplit(" ", 1)[0] + "…"


def _vigencia(doc: Documento) -> str:
    if doc.reemplazado_por:
        return f"\n\nOjo: este artículo ya no está vigente, lo reemplazó el {doc.reemplazado_por}."
    if doc.modificado_por:
        return f"\n\nLo complementa: {', '.join(doc.modificado_por)}."
    return ""


def mostrar(corpus: Corpus, refs: list[str]) -> str:
    partes = []
    for ref in refs:
        doc = corpus.get(ref)
        if doc is None:
            partes.append(NO_ENCONTRADA.format(ref=ref))
            continue
        origen = {"Reglamento": "el reglamento", "Acta": f"el acta del {doc.fecha}"}.get(
            doc.tipo, f"el documento {ref.split('#')[0]}")
        partes.append(f"Esto dice el {ref} ({doc.titulo}), tal como está en {origen}:\n\n"
                      f"«{_recortar(doc.texto)}»{_vigencia(doc)}")
    return "\n\n".join(partes)
