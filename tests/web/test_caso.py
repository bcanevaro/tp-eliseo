"""Página del caso (lectura): VC-050 a VC-055, VC-064, VC-010/011 con /casos/{id} y BR-003."""
import re

from eliseo.panel import servicio
from eliseo.plataforma import escritura
from eliseo.plataforma.db import get_conn
from eliseo.schemas import AccionAdmin, Adjunto, Caso, Dictamen, EstadoCaso, ReclamoBorrador
from tests.cuentas_demo import sesion_demo


def _registrar_caso_completo(unidad_id: str = "R4520-4B", *, fotos=None, verificacion=None,
                             hipotesis=None, estado=EstadoCaso.PENDIENTE_APROBACION) -> int:
    conn = get_conn()
    caso = escritura.registrar_caso(conn, Caso(
        consorcio_id="R4520",
        unidad_id=unidad_id,
        estado=estado,
        reclamo=ReclamoBorrador(
            descripcion="Hay humedad en el techo del baño y gotea desde hace una semana.",
            ambiente="baño",
            desde_cuando="hace una semana",
            gotea=True,
            fotos=fotos or [],
        ),
    ))
    dictamen = Dictamen.model_validate({
        "hechos": [
            "Humedad con goteo en el techo del baño del 4°B.",
            "El baño está debajo del 5°B.",
        ],
        "afirmaciones_sin_evidencia": ["Seguro es el de arriba, ya pasó otra vez."],
        "hipotesis": hipotesis if hipotesis is not None else [
            {
                "id": "A",
                "responsable": "consorcio",
                "descripcion": "Pérdida en la montante común de la columna B.",
                "citas": ["REG-15"],
                "a_favor": ["Afecta la columna húmeda central."],
                "en_contra": ["No hay antecedentes recientes en la montante."],
                "confirmaria": "Abrir la tapa de inspección de la montante.",
            },
            {
                "id": "B",
                "responsable": "unidad",
                "descripcion": "Filtración en el desagüe privado del 5°B.",
                "citas": ["REG-15"],
                "a_favor": ["La mancha está justo debajo del baño de arriba."],
                "en_contra": ["El 5°B no reportó obras."],
                "confirmaria": "Revisar el baño del 5°B con el propietario.",
            },
        ],
        "recomendacion": {
            "tipo": "inspeccion",
            "accion": "Coordinar visita del plomero del consorcio en 4°B y 5°B.",
        },
        "mensaje_vecino": "Recibimos tu reclamo y vamos a coordinar una inspección técnica.",
    })
    escritura.guardar_dictamen(
        conn, caso.caso_id, dictamen,
        verificacion=verificacion if verificacion is not None else {"ok": True, "fallas": []},
    )
    return caso.caso_id


def _bloque_ubicacion(html: str) -> str:
    inicio = html.index('aria-label="Ubicación"')
    return html[inicio:html.index("</section>", inicio)]


def test_vc050_y_vc053_caso_con_dictamen_completo(cliente_admin):
    """VC-050 y VC-053: encabezado, reclamo, dictamen completo y etiqueta de IA."""
    caso_id = _registrar_caso_completo()
    r = cliente_admin.get(f"/casos/{caso_id}")
    assert r.status_code == 200
    html = r.text

    # Encabezado (FR-050): número, título, estado, unidad, vecino, teléfono.
    assert f"Caso #{caso_id}" in html
    assert "Pendiente de aprobación" in html
    assert "4°B" in html
    assert "Sofía Lagos" in html
    assert "+5491100000402" in html

    # Reclamo (FR-050): descripción, ambiente, desde, gotea, fotos.
    assert "Hay humedad en el techo del baño y gotea desde hace una semana." in html
    assert "baño" in html
    assert "hace una semana" in html
    assert "Sí" in html

    # Etiqueta de IA (FR-053 / VC-053).
    assert "Escrito por la IA · revisalo antes de aprobar" in html

    # Dictamen completo (FR-050): hechos, afirmaciones sin evidencia, hipótesis, a favor, en contra,
    # confirmaría, recomendación, mensaje propuesto y verificador.
    assert "Humedad con goteo en el techo del baño del 4°B." in html
    assert "Seguro es el de arriba, ya pasó otra vez." in html
    assert "Hipótesis A" in html
    assert "responsable: el consorcio" in html
    assert "Pérdida en la montante común de la columna B." in html
    assert "Afecta la columna húmeda central." in html
    assert "No hay antecedentes recientes en la montante." in html
    assert "Abrir la tapa de inspección de la montante." in html
    assert "Hipótesis B" in html
    assert "responsable: la unidad" in html
    assert "Recomendación: inspección." in html
    assert "Coordinar visita del plomero del consorcio en 4°B y 5°B." in html
    assert "Recibimos tu reclamo y vamos a coordinar una inspección técnica." in html
    assert "Todas las citas existen y están vigentes." in html


def test_vc051_fotos_en_disco_y_aislamiento(cliente_admin, fabrica_clientes, edificios_extra, ingresar, tmp_path):
    """VC-051: miniatura carga desde /casos/{id}/fotos/0; otra administración recibe 404."""
    contenido = b"\x89PNG\r\n\x1a\nfoto-de-prueba"
    ruta = tmp_path / "humedad.png"
    ruta.write_bytes(contenido)
    caso_id = _registrar_caso_completo(fotos=[Adjunto(tipo="foto", file_id="f0", ruta_local=str(ruta))])

    html = cliente_admin.get(f"/casos/{caso_id}").text
    assert f'src="/casos/{caso_id}/fotos/0"' in html

    r_foto = cliente_admin.get(f"/casos/{caso_id}/fotos/0")
    assert r_foto.status_code == 200
    assert r_foto.content == contenido

    # BR-003: descarga devuelve el mismo archivo también con HX-Request.
    r_foto_hx = cliente_admin.get(f"/casos/{caso_id}/fotos/0", headers={"HX-Request": "true"})
    assert r_foto_hx.status_code == 200
    assert r_foto_hx.content == contenido

    # Índice inexistente → 404.
    assert cliente_admin.get(f"/casos/{caso_id}/fotos/1").status_code == 404

    # Otra administración → 404 (FR-010, VC-051).
    otro = fabrica_clientes()
    assert ingresar(otro, *edificios_extra["CUENTA_PEREYRA"]).status_code == 303
    assert otro.get(f"/casos/{caso_id}/fotos/0").status_code == 404


def test_fotos_en_supabase_storage(cliente_admin, monkeypatch):
    """Con el bot en otra máquina, la foto está en Storage: el panel la muestra y la sirve desde ahí."""
    from eliseo import archivos

    contenido = b"JFIF-foto-en-storage"
    pedidas = []

    class StorageFalso:
        def download(self, ruta):
            pedidas.append(ruta)
            if ruta != "fotos/abc.jpg":
                raise RuntimeError("no existe")
            return contenido

    monkeypatch.setattr(archivos, "_storage", lambda: StorageFalso())
    caso_id = _registrar_caso_completo(fotos=[
        Adjunto(tipo="foto", file_id="f0", ruta_local="storage:fotos/abc.jpg", mime="image/jpeg"),
        Adjunto(tipo="foto", file_id="f1", ruta_local="storage:fotos/borrada.jpg", mime="image/jpeg"),
    ])

    html = cliente_admin.get(f"/casos/{caso_id}").text
    assert f'src="/casos/{caso_id}/fotos/0"' in html

    r = cliente_admin.get(f"/casos/{caso_id}/fotos/0")
    assert r.status_code == 200
    assert r.content == contenido
    assert r.headers["content-type"] == "image/jpeg"
    assert cliente_admin.get(f"/casos/{caso_id}/fotos/1").status_code == 404
    assert pedidas == ["fotos/abc.jpg", "fotos/borrada.jpg"]


def test_guardar_foto_sube_a_storage_o_a_disco(monkeypatch, tmp_path):
    """El bot guarda la foto en Storage si está configurado; si no, en data/fotos con la ruta del archivo."""
    from eliseo import archivos

    subidas = {}

    class StorageFalso:
        def upload(self, ruta, contenido, opciones):
            subidas[ruta] = (contenido, opciones["content-type"])

    monkeypatch.setattr(archivos, "_con_storage", lambda: True)
    monkeypatch.setattr(archivos, "_storage", lambda: StorageFalso())
    assert archivos.guardar_foto("AgAD x.jpg", b"jpg") == "storage:fotos/AgAD_x.jpg"
    assert subidas == {"fotos/AgAD_x.jpg": (b"jpg", "image/jpeg")}

    monkeypatch.setattr(archivos, "_con_storage", lambda: False)
    monkeypatch.setattr(archivos, "FOTOS_DIR", tmp_path)
    ruta = archivos.guardar_foto("AgAD.jpg", b"jpg")
    assert ruta == str(tmp_path / "AgAD.jpg")
    assert archivos.leer_foto(ruta) == b"jpg"
    assert archivos.leer_foto(str(tmp_path / "otra.jpg")) is None


def test_vc052_caso_en_analisis_sin_dictamen(cliente_admin):
    """VC-052: EN_ANALISIS sin dictamen muestra el mensaje de FR-052 y ningún panel de decisión."""
    conn = get_conn()
    caso = escritura.registrar_caso(conn, Caso(
        consorcio_id="R4520", unidad_id="R4520-3A", estado=EstadoCaso.EN_ANALISIS,
        reclamo=ReclamoBorrador(descripcion="Pérdida en la cocina", ambiente="cocina"),
    ))
    r = cliente_admin.get(f"/casos/{caso.caso_id}")
    assert r.status_code == 200
    html = r.text
    assert "Todavía no hay dictamen para este caso." in html
    assert "Tu decisión" not in html
    assert "Decisión: en la iteración 6" not in html


def test_vc054_citas_verificada_y_rechazada(cliente_admin):
    """VC-054: cita verificada muestra fuente y cita rechazada muestra motivo, con íconos distintos."""
    caso_id = _registrar_caso_completo(
        hipotesis=[{
            "id": "A",
            "responsable": "unidad",
            "descripcion": "Pérdida en el flexible del 5°B.",
            "citas": ["REG-15", "REG-99"],
            "a_favor": ["Coincide con la vertical."],
            "en_contra": [],
            "confirmaria": "Inspección visual.",
        }],
        verificacion={
            "ok": False,
            "fallas": [{"cita": "REG-99", "motivo": "no existe en el reglamento vigente"}],
        },
    )
    html = cliente_admin.get(f"/casos/{caso_id}").text

    bloques = re.findall(r'<details class="c-citation c-citation--(verificada|rechazada)">(.*?)</details>', html, re.S)
    assert len(bloques) == 2
    por_variante = dict(bloques)
    assert set(por_variante) == {"verificada", "rechazada"}

    # Verificada: muestra el texto de la fuente de REG-15.
    assert "REG-15" in por_variante["verificada"]
    assert "uso exclusivo" in por_variante["verificada"].lower()

    # Rechazada: muestra el motivo del verificador.
    assert "REG-99" in por_variante["rechazada"]
    assert "no existe en el reglamento vigente" in por_variante["rechazada"]

    # Íconos distintos entre verificada y rechazada.
    svg_ok = re.search(r"<svg[^>]*>(.*?)</svg>", por_variante["verificada"], re.S).group(1)
    svg_err = re.search(r"<svg[^>]*>(.*?)</svg>", por_variante["rechazada"], re.S).group(1)
    assert svg_ok != svg_err


def test_vc055_tarjeta_ubicacion_4b_y_1a(cliente_admin):
    """VC-055: 4°B en edificio de 6 pisos muestra 6°B, 5°B, 4°B y 3°B; 1°A muestra 3°A, 2°A y 1°A."""
    caso_4b = _registrar_caso_completo(unidad_id="R4520-4B")
    ubic_4b = _bloque_ubicacion(cliente_admin.get(f"/casos/{caso_4b}").text)
    celdas_4b = re.findall(r'class="c-unit-cell__etiqueta">([^<]+)<', ubic_4b)
    assert celdas_4b == ["6°B", "5°B", "4°B", "3°B"]
    assert re.search(r'c-unit-cell--selected[^>]*>.*?4°B', ubic_4b, re.S)
    assert re.search(r'c-unit-cell--arriba[^>]*>.*?5°B', ubic_4b, re.S)

    caso_1a = _registrar_caso_completo(unidad_id="R4520-1A")
    ubic_1a = _bloque_ubicacion(cliente_admin.get(f"/casos/{caso_1a}").text)
    celdas_1a = re.findall(r'class="c-unit-cell__etiqueta">([^<]+)<', ubic_1a)
    assert celdas_1a == ["3°A", "2°A", "1°A"]


def test_panel_decision_solo_si_esperando_decision(cliente_admin, caso_esperando_decision):
    """El panel 'Tu decisión' aparece con el formulario de decisión cuando esperando_decision."""
    html = cliente_admin.get(f"/casos/{caso_esperando_decision}").text
    assert 'id="caso-decision"' in html
    assert "Tu decisión" in html
    assert "Revisar y confirmar" in html
    assert "Decisión: en la iteración 6" not in html


def test_vc064_caso_aprobado_muestra_registro_sin_panel_decision(cliente_admin, caso_esperando_decision):
    """VC-064: caso APROBADO muestra decisión (acción, autor, fecha), pedido y precedente, sin panel."""
    from eliseo.web import i18n

    sesion = sesion_demo()
    decision = servicio.armar_decision(AccionAdmin.APROBAR, sesion)
    servicio.decidir(sesion, caso_esperando_decision, decision)
    det = servicio.detalle_caso(sesion, caso_esperando_decision)
    assert det.caso.estado is EstadoCaso.APROBADO
    assert det.decisiones and det.pedidos and det.precedente

    html = cliente_admin.get(f"/casos/{caso_esperando_decision}").text
    assert "Tu decisión" not in html
    assert "Decisión: en la iteración 6" not in html
    assert "Aprobar" in html
    assert sesion.email in html
    assert i18n.fecha_hora(det.decisiones[0]["creado"]) in html
    assert det.pedidos[0]["descripcion"] in html
    assert det.precedente["prec_id"] in html


def test_fr064_rechazo_muestra_motivo_y_mensaje_final(cliente_admin, caso_esperando_decision):
    """FR-064: decisión de rechazo muestra motivo y mensaje final al vecino."""
    sesion = sesion_demo()
    decision = servicio.armar_decision(
        AccionAdmin.RECHAZAR, sesion,
        motivo="Ya hay una inspección programada por la obra de la montante.",
        mensaje_final="El plomero pasa el jueves a las 10.",
    )
    servicio.decidir(sesion, caso_esperando_decision, decision)
    html = cliente_admin.get(f"/casos/{caso_esperando_decision}").text
    assert "Rechazar" in html
    assert "Ya hay una inspección programada por la obra de la montante." in html
    assert "El plomero pasa el jueves a las 10." in html
    assert "Tu decisión" not in html


def test_vc010_y_vc011_aislamiento_y_activacion_de_edificio(
    cliente_admin, fabrica_clientes, edificios_extra, ingresar, picker, edificio_en_sesion, post_csrf,
):
    """VC-010: caso ajeno e inexistente dan 404 idéntico. VC-011: abrir caso de otro edificio lo activa."""
    caso_corrientes = edificios_extra["CASO_CORRIENTES"]

    # Activar Rivadavia 4520 primero, luego abrir caso de Corrientes 1200 → activa Corrientes 1200.
    post_csrf(cliente_admin, "/edificio-activo", {"consorcio_id": edificios_extra["RIVADAVIA"], "origen": "/"})
    assert edificio_en_sesion(cliente_admin) == edificios_extra["RIVADAVIA"]

    r = cliente_admin.get(f"/casos/{caso_corrientes}")
    assert r.status_code == 200
    assert edificio_en_sesion(cliente_admin) == edificios_extra["CORRIENTES"]
    picker_actual, _ = picker
    assert picker_actual(r.text) == "Consorcio Corrientes 1200"

    # VC-010: otra administración pide el mismo caso → 404 idéntico al de un caso inexistente.
    otro = fabrica_clientes()
    assert ingresar(otro, *edificios_extra["CUENTA_PEREYRA"]).status_code == 303
    r_ajeno = otro.get(f"/casos/{caso_corrientes}")
    r_inexistente = otro.get("/casos/999999")
    assert r_ajeno.status_code == 404
    assert r_inexistente.status_code == 404
    assert r_ajeno.text == r_inexistente.text


def test_br003_caso_completo_y_fragmento_htmx(cliente_admin):
    """BR-003: sin HX-Request devuelve documento completo; con HX-Request devuelve fragmento."""
    caso_id = _registrar_caso_completo()
    r_full = cliente_admin.get(f"/casos/{caso_id}")
    r_frag = cliente_admin.get(f"/casos/{caso_id}", headers={"HX-Request": "true"})
    assert r_full.status_code == 200 and "<html" in r_full.text
    assert r_frag.status_code == 200 and "<html" not in r_frag.text and f"Caso #{caso_id}" in r_frag.text
