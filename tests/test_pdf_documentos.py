"""Reglamentos y actas en PDF (change documentos-pdf): del PDF al formato del corpus, sin LLM."""
from __future__ import annotations

import pytest

from eliseo import pdf_documentos as pdf
from eliseo.panel import documentos as panel_docs
from tests.cuentas_demo import sesion_demo
from tests.pdf_simple import pdf_con_texto

REGLAMENTO = [
    ["REGLAMENTO DE COPROPIEDAD Y ADMINISTRACIÓN",
     "Escritura otorgada en la Ciudad de Buenos Aires, el 15 de junio de 1998.",
     "ARTÍCULO 1°: OBJETO. El presente reglamento regula el uso de las partes",
     "comunes y privativas del edificio.",
     "ARTICULO 2°.- Partes comunes: son partes comunes el hall, las escale-",
     "ras, la terraza y los conductos de agua.",
     "Se enumeran:",
     "1. hall",
     "2. terraza"],
    ["Art. 3 - Queda prohibido tener animales que molesten a los vecinos.",
     "ARTÍCULO CUARTO: DESTINO. Las unidades se destinan exclusivamente a vivienda."],
]
ACTA = [
    ["ACTA DE ASAMBLEA ORDINARIA",
     "En la Ciudad de Buenos Aires, a los 18 días del mes de abril de 2023, se reúnen los propietarios.",
     "PRIMERO: Designación de dos propietarios para firmar el acta.",
     "SEGUNDO: Horario de obras. Se aprueba que las obras ruidosas se hagan de 9 a 18 h.",
     "TERCERO: Fondo de reserva. Se aprueba aumentarlo al 7 %."],
]


@pytest.mark.parametrize("texto, numero", [
    ("primero", 1), ("Tercero", 3), ("décimo", 10), ("décimo quinto", 15), ("undécimo", 11), ("duodécimo", 12),
    ("vigésimo", 20), ("vigésimo primero", 21), ("trigésimo noveno", 39), ("hola", None), ("décimo hola", None),
])
def test_ordinales(texto, numero):
    assert pdf.ordinal(texto) == numero


@pytest.mark.parametrize("texto, fecha", [
    ("Buenos Aires, 15 de junio de 1998.", "1998-06-15"),
    ("a los 18 días del mes de abril de 2023", "2023-04-18"),
    ("a los 3 (tres) días del mes de setiembre del año 2021", "2021-09-03"),
    ("Fecha: 05/11/2024", "2024-11-05"),
    ("sin fecha", None),
    ("31/02/2024 no existe", None),
])
def test_fechas(texto, fecha):
    assert pdf.fecha(texto) == fecha


def test_reglamento_en_pdf_queda_en_el_formato_del_corpus():
    md = pdf.a_markdown("Reglamento", pdf.texto(pdf_con_texto(REGLAMENTO)))
    assert "<!-- fecha: 1998-06-15 -->" in md
    assert "## REG-1 · Objeto\nOBJETO. El presente reglamento regula el uso de las partes comunes y privativas del edificio." in md
    # Une el corte de palabra y deja la lista numerada adentro del artículo 2.
    assert "## REG-2 · Partes comunes\nPartes comunes: son partes comunes el hall, las escaleras, la terraza" in md
    assert "1. hall 2. terraza" in md
    assert "## REG-3 · Queda prohibido tener animales que molesten a…" in md
    assert "## REG-4 · Destino\nDESTINO. Las unidades se destinan exclusivamente a vivienda." in md
    assert md.count("## REG-") == 4


def test_acta_en_pdf_con_puntos_ordinales():
    md = pdf.a_markdown("Acta", pdf.texto(pdf_con_texto(ACTA)))
    assert "<!-- fecha: 2023-04-18 -->" in md
    assert "## ACTA-2023-04-18#1 · Designación de dos propietarios para firmar el acta" in md
    assert "## ACTA-2023-04-18#2 · Horario de obras" in md and "## ACTA-2023-04-18#3 · Fondo de reserva" in md


def test_acta_numerada_y_fecha_del_formulario():
    texto = "Acta de reunión\n1) Pintura del hall: se aprueba.\n2) Ascensor: se cambia la botonera.\n"
    md = pdf.a_markdown("Acta", texto, fecha_doc="2024-03-01")
    assert "## ACTA-2024-03-01#1 · Pintura del hall" in md and "## ACTA-2024-03-01#2 · Ascensor" in md


def test_sin_articulos_ni_texto():
    with pytest.raises(pdf.ErrorPdf, match="No encontré artículos"):
        pdf.a_markdown("Reglamento", "Un texto cualquiera sin artículos numerados que se puedan reconocer.")
    with pytest.raises(pdf.ErrorPdf, match="imagen escaneada"):
        pdf.texto(pdf_con_texto([["  "]]))
    with pytest.raises(pdf.ErrorPdf, match="dañado"):
        pdf.texto(b"%PDF-1.4\nesto no es un pdf")


def test_el_panel_revisa_y_guarda_un_pdf(conn):
    sesion = sesion_demo()
    contenido = pdf_con_texto(REGLAMENTO)
    # Las actas de la demo modifican artículos que este reglamento corto no tiene: primero se dan de baja.
    for acta in [d for d in panel_docs.listar(sesion, "R4520", conn) if d["tipo"] == "Acta" and d["estado"] == "activo"]:
        panel_docs.dar_de_baja(sesion, "R4520", acta["doc_id"], conn)
    rev = panel_docs.revisar(sesion, "R4520", "Reglamento", contenido, conn)
    assert rev.ok, rev.errores
    assert [s.ref for s in rev.secciones] == ["REG-1", "REG-2", "REG-3", "REG-4"]
    doc_id = panel_docs.confirmar(sesion, "R4520", "Reglamento", contenido, "reglamento.pdf", conn)
    nombre, original = panel_docs.original(sesion, doc_id, conn)
    assert nombre == "reglamento.pdf" and original == contenido
    guardado = conn.execute("SELECT contenido_md FROM documentos WHERE doc_id = ?", (doc_id,)).fetchone()["contenido_md"]
    assert guardado.startswith("# Reglamento de Copropiedad") and "## REG-4 · Destino" in guardado


def test_un_pdf_sin_fecha_pide_la_fecha(conn):
    sesion = sesion_demo()
    sin_fecha = pdf_con_texto([["Acta", "1) Pintura del hall: se aprueba.", "2) Ascensor: se cambia la botonera."]])
    rev = panel_docs.revisar(sesion, "R4520", "Acta", sin_fecha, conn)
    assert not rev.ok and any("Falta la fecha" in str(e) for e in rev.errores)
    rev = panel_docs.revisar(sesion, "R4520", "Acta", sin_fecha, conn, fecha="2026-03-01")
    assert rev.ok and rev.ref == "ACTA-2026-03-01"


def test_otro_documento_en_pdf_se_parte_por_tramos_con_el_codigo_del_archivo():
    """Un instructivo sin artículos ni puntos: secciones de ~1500 caracteres, código del nombre del archivo."""
    oracion = "Para inscribir el consorcio hay que cargar el formulario y la constancia de CUIT."
    texto_doc = "\n".join([oracion] * 80)  # ~6.600 caracteres
    md = pdf.a_markdown("Otro", texto_doc, fecha_doc="2024-02-23", titulo_doc="Instructivo Registro (2024).pdf")
    assert md.startswith("# Instructivo Registro (2024)\n")
    refs = [l.split(" · ")[0][3:] for l in md.splitlines() if l.startswith("## ")]
    assert refs == [f"DOC-INSTRUCTIVO-REGISTRO-2024#{n}" for n in range(1, len(refs) + 1)] and len(refs) >= 4
    secciones = md.split("\n## ")[1:]
    assert all(len(s) <= pdf.MAX_SECCION + 200 for s in secciones)
    assert pdf.codigo("Reglamento interno — versión 2.pdf") == "REGLAMENTO-INTERNO-VERSION-2"
    assert pdf.codigo(".pdf") == "DOCUMENTO"
