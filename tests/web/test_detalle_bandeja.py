"""Panel de detalle de la bandeja (spec panel-web FR-040 a FR-044): VC-040 a VC-044, más FR-010
(derivación de otra administración) y BR-004 (sin token) para los POST de derivaciones."""
import json
import re

HX = {"HX-Request": "true"}


def _estado(derivacion_id: int) -> str:
    from eliseo.panel import servicio
    from tests.cuentas_demo import sesion_demo

    return servicio.derivacion(sesion_demo(), derivacion_id)["estado"]


def _dd(html: str, termino: str) -> str:
    m = re.search(rf'<dt class="c-definition-list__termino">{re.escape(termino)}</dt>\s*'
                  r'<dd class="c-definition-list__valor">([^<]*)</dd>', html)
    assert m, f"falta {termino!r} en el detalle"
    return m.group(1)


def _toast(respuesta) -> str:
    return json.loads(respuesta.headers["HX-Trigger"])["toast"]["mensaje"]


def test_vc040_derivacion_sin_fuente(cliente_admin, bandeja_demo, bandeja_html):
    _, _, detalle = bandeja_html
    vecino = bandeja_demo["VECINOS"]["R4520-6A"]
    d = detalle(cliente_admin.get(f"/?sel={bandeja_demo['SIN_FUENTE']}").text)
    assert 'class="c-badge c-badge--consulta c-badge--md">Consulta sin fuente<' in d
    assert f'class="c-detail-header__titulo">{vecino["nombre"]}<' in d
    assert "· 6°A<" in d and ">6°A</span>" in d
    assert _dd(d, "Teléfono") == vecino["telefono"]
    assert re.fullmatch(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}", _dd(d, "Recibido"))
    assert "¿Puedo poner un split en el balcón?" in d
    assert _dd(d, "Qué pasó") == "El bot no encontró una fuente que responda esto y no contestó."


def test_vc040_otros_tipos_sin_la_frase_de_sin_fuente(cliente_admin, bandeja_demo, bandeja_html):
    _, _, detalle = bandeja_html
    d = detalle(cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text)
    assert 'c-badge--urgente c-badge--md">Urgencia<' in d and "olor a gas" in d
    assert "no encontró una fuente" not in d
    d = detalle(cliente_admin.get(f"/?sel={bandeja_demo['HABLAR']}").text)
    assert 'c-badge--persona c-badge--md">Pide hablar con una persona<' in d


def test_vc041_responder(cliente_admin, bandeja_demo, post_csrf, bandeja_html):
    filas, fila_elegida, detalle = bandeja_html
    id_, sel = bandeja_demo["SIN_FUENTE_ID"], bandeja_demo["SIN_FUENTE"]
    r = post_csrf(cliente_admin, f"/derivaciones/{id_}/respuesta", {"texto": "No está permitido.", "grupo": ""},
                  headers=HX)
    assert r.status_code == 200
    assert _toast(r) == "Respuesta encolada para el vecino."
    assert _estado(id_) == "respondida por admin@demo.eliseo.test"
    # La lista actualizada (sin el elemento), la franja y el detalle del nuevo primero, fuera de banda.
    assert sel not in filas(r.text) and len(filas(r.text)) == 4
    assert '<div class="p-bandeja__resumen" id="bandeja-resumen" hx-swap-oob="true">' in r.text
    assert '<div class="p-bandeja__detalle" id="bandeja-detalle" hx-swap-oob="true">' in r.text
    assert fila_elegida(r.text) == bandeja_demo["URGENCIA"] and "olor a gas" in detalle(r.text)
    assert r.headers["HX-Push-Url"] == f"/?sel={bandeja_demo['URGENCIA']}"
    # Lo que se encoló para el vecino.
    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn

    telefono = bandeja_demo["VECINOS"]["R4520-6A"]["telefono"]
    (m,) = [m for _, d, m in escritura.outbox_pendientes(get_conn()) if d == f"vecino:{telefono}"]
    assert m.texto == "No está permitido." and m.de_la_administracion


def test_vc041_formulario_y_boton_deshabilitado(cliente_admin, bandeja_demo, bandeja_html):
    _, _, detalle = bandeja_html
    id_ = bandeja_demo["URGENCIA_ID"]
    d = detalle(cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text)
    form = re.search(r"<form [^>]*>", d).group(0)
    assert f'action="/derivaciones/{id_}/respuesta"' in form and f'hx-post="/derivaciones/{id_}/respuesta"' in form
    assert 'hx-target="#bandeja-filas"' in form
    assert 'name="csrf_token"' in d and 'name="grupo"' in d
    assert re.search(r'<textarea class="c-field__control" id="campo-texto" name="texto"[^>]*data-habilita-envio="true"', d)
    assert re.search(r'<button class="c-button c-button--primary" type="submit" disabled data-envio="true">'
                     r'<span class="c-button__texto">Enviar respuesta</span>', d)


def test_vc041_texto_vacio_no_cambia_nada(cliente_admin, bandeja_demo, post_csrf, bandeja_html):
    _, _, detalle = bandeja_html
    id_ = bandeja_demo["SIN_FUENTE_ID"]
    r = post_csrf(cliente_admin, f"/derivaciones/{id_}/respuesta", {"texto": "   "}, headers=HX)
    assert r.status_code == 422
    assert r.headers["HX-Retarget"] == "#bandeja-detalle" and r.headers["HX-Reswap"] == "outerHTML"
    assert "HX-Trigger" not in r.headers
    assert 'class="c-field__error"' in detalle(r.text) and "balcón" in detalle(r.text)
    assert _estado(id_) == "pendiente"
    # Sin HTMX: la página entera con el error.
    r = post_csrf(cliente_admin, f"/derivaciones/{id_}/respuesta", {"texto": ""})
    assert r.status_code == 422 and "<html" in r.text and 'class="c-field__error"' in r.text
    assert _estado(id_) == "pendiente"


def test_vc042_marcar_como_resuelta(cliente_admin, bandeja_demo, post_csrf, bandeja_html):
    filas, _, _ = bandeja_html
    id_, sel = bandeja_demo["SIN_FUENTE_ID"], bandeja_demo["SIN_FUENTE"]
    d = cliente_admin.get(f"/?sel={sel}").text
    assert re.search(rf'<button class="c-button c-button--destructive" type="submit" formaction="/derivaciones/{id_}/descartar"'
                     rf' hx-post="/derivaciones/{id_}/descartar"><span class="c-button__texto">Marcar como resuelta sin '
                     r'responder</span>', d)
    r = post_csrf(cliente_admin, f"/derivaciones/{id_}/descartar", {"grupo": "sin_fuente"}, headers=HX)
    assert r.status_code == 200
    assert _estado(id_) == "descartada por admin@demo.eliseo.test"
    assert _toast(r) == "Marcada como resuelta sin responder."
    # Conserva el filtro: el grupo queda vacío ("Nada pendiente").
    assert filas(r.text) == [] and "Nada pendiente" in r.text
    assert r.headers["HX-Push-Url"] == "/?grupo=sin_fuente"


def test_vc041_vc042_sin_htmx_redirigen_a_la_bandeja(cliente_admin, bandeja_demo, post_csrf):
    r = post_csrf(cliente_admin, f"/derivaciones/{bandeja_demo['URGENCIA_ID']}/descartar", {"grupo": "urgencias"},
                  follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?grupo=urgencias"
    r = post_csrf(cliente_admin, f"/derivaciones/{bandeja_demo['HABLAR_ID']}/respuesta", {"texto": "Listo."},
                  follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_vc043_caso_por_aprobar(cliente_admin, bandeja_demo, bandeja_html):
    _, _, detalle = bandeja_html
    n = bandeja_demo["PENDIENTE_ID"]
    vecino = bandeja_demo["VECINOS"]["R4520-4B"]
    d = detalle(cliente_admin.get(f"/?sel={bandeja_demo['PENDIENTE']}").text)
    assert f'class="c-detail-header__titulo">Caso #{n} · {vecino["nombre"]}<' in d
    assert "· 4°B<" in d
    assert "Humedad en el techo del baño, gotea." in d
    assert 'c-badge--pendiente c-badge--md">Dictamen por aprobar<' in d
    assert _dd(d, "Dictamen") == "versión 1 · 2 hipótesis"
    assert _dd(d, "Verificador") == "Todas las citas existen y están vigentes"
    assert _dd(d, "Recomendación") == "Inspección"
    assert re.search(rf'<a class="c-button c-button--primary c-button--block" href="/casos/{n}">'
                     r'<span class="c-button__texto">Revisar y decidir</span>', d)
    assert "<form" not in d


def test_vc044_reclamo_incompleto(cliente_admin, bandeja_demo, bandeja_html):
    _, _, detalle = bandeja_html
    n = bandeja_demo["INCOMPLETO_ID"]
    d = detalle(cliente_admin.get(f"/?sel={bandeja_demo['INCOMPLETO']}").text)
    assert f"Caso #{n} · " in d and "Ruido fuerte en el ascensor." in d
    assert _dd(d, "Ambiente") == "ascensor"
    assert _dd(d, "Desde") == "—"
    assert _dd(d, "Gotea") == "—"
    assert _dd(d, "Fotos") == "0"
    assert "Todavía no hay dictamen para este caso" in d
    assert f'href="/casos/{n}"' in d
    # Sin acciones: ni botones ni formularios.
    assert "<button" not in d and "<form" not in d and "<textarea" not in d


def test_vc010_derivacion_de_otra_administracion(cliente_admin, edificios_extra, post_csrf):
    from eliseo.plataforma import escritura
    from eliseo.plataforma.db import get_conn

    ajena = escritura.crear_derivacion(get_conn(), "sin_fuente", "¿Hay pileta?", consorcio_id=edificios_extra["AVENIDA"])
    respuestas = [post_csrf(cliente_admin, f"/derivaciones/{i}/{accion}", datos)
                  for i in (ajena, 999999)
                  for accion, datos in (("respuesta", {"texto": "Hola"}), ("respuesta", {"texto": ""}),
                                        ("descartar", {}))]
    assert [r.status_code for r in respuestas] == [404] * 6
    assert len({r.text for r in respuestas}) == 1
    estado = get_conn().execute("SELECT estado FROM derivaciones WHERE id = ?", (ajena,)).fetchone()["estado"]
    assert estado == "pendiente"


def test_vc123_post_de_derivaciones_sin_token(cliente_admin, bandeja_demo):
    id_ = bandeja_demo["SIN_FUENTE_ID"]
    for url, datos in ((f"/derivaciones/{id_}/respuesta", {"texto": "Hola"}), (f"/derivaciones/{id_}/descartar", {})):
        assert cliente_admin.post(url, data=datos).status_code == 403
        assert cliente_admin.post(url, data=datos, headers=HX).status_code == 403
    assert _estado(id_) == "pendiente"


def test_vc136_responder_y_descartar_sin_dialogo(cliente_admin, bandeja_demo):
    """BR-040: responder o descartar una derivación no pasa por confirm_dialog."""
    d = cliente_admin.get(f"/?sel={bandeja_demo['URGENCIA']}").text
    assert "c-confirm-dialog" not in d and "hx-confirm" not in d


def test_queja_de_convivencia_derivada_muestra_motivo_y_avisos(cliente_admin, bandeja_html):
    from datetime import datetime, timedelta, timezone

    from eliseo import convivencia
    from eliseo.plataforma import lectura
    from eliseo.plataforma.db import get_conn

    conn = get_conn()
    sofia = lectura.identidad_por_telefono(conn, "+5491100000402")
    arriba = dict(conn.execute("SELECT unidad_id, unidad, piso, depto FROM unidades WHERE unidad_id = 'R4520-5B'")
                  .fetchone())
    t0 = datetime.now(timezone.utc) - timedelta(days=5)
    for n in range(4):
        r = convivencia.registrar_queja(conn, sofia, arriba, "ruido", "música fuerte", ahora=t0 + timedelta(days=n))
    assert r.accion == "derivado"

    _, _, detalle = bandeja_html
    d = detalle(cliente_admin.get(f"/?sel=derivacion-{r.derivacion_id}").text)
    assert ">Queja de convivencia<" in d
    assert _dd(d, "Motivo") == "ruido"
    assert _dd(d, "Unidad de la que se queja") == "5°B"
    assert len(_dd(d, "Avisos automáticos enviados").split(" · ")) == 3


def _pedido_de_hablar() -> int:
    """Sofía (4°B) cuenta un problema y pide hablar con la administración. Devuelve el id del pedido."""
    from eliseo import textos
    from eliseo.grafo import runtime
    from eliseo.plataforma.db import get_conn
    from eliseo.schemas import MensajeEntrante

    runtime._grafos.cache_clear()
    runtime._checkpointer.cache_clear()
    for kw in ({"telefono_compartido": "+5491100000402"}, {"texto": "se me llueve el baño"},
               {"texto": textos.BOTON_HABLAR}):
        runtime.procesar_mensaje(MensajeEntrante(chat_id="c-hablar", usuario_canal_id="u-hablar", **kw))
    (derivacion_id,) = get_conn().execute(
        "SELECT MAX(id) FROM derivaciones WHERE tipo = 'hablar_con_admin'").fetchone()
    return derivacion_id


def _vecino_escribe(texto: str) -> list:
    from eliseo.grafo import runtime
    from eliseo.schemas import MensajeEntrante

    return runtime.procesar_mensaje(MensajeEntrante(chat_id="c-hablar", usuario_canal_id="u-hablar", texto=texto))


def _burbujas(html: str) -> list[tuple[str, str]]:
    return re.findall(r'c-chat-bubble--(vecino|bot|administracion)">\s*(?:<strong[^>]*>[^<]*</strong>\s*)?'
                      r'<span class="c-chat-bubble__texto">([^<]*)</span>', html)


def test_pedido_de_hablar_muestra_la_conversacion_con_el_bot(cliente_admin, db_path, bandeja_html):
    """Cuando el vecino pide hablar con la administración, el detalle muestra lo que venía hablando
    con el bot, para que la administración le escriba con contexto, y el campo para escribirle."""
    from eliseo import textos

    derivacion_id = _pedido_de_hablar()
    _, _, detalle = bandeja_html
    d = detalle(cliente_admin.get(f"/?sel=derivacion-{derivacion_id}").text)
    assert "Conversación" in d and "le sigue contestando el bot" in d
    burbujas = _burbujas(d)
    assert ("vecino", "se me llueve el baño") in burbujas
    assert any(de == "bot" and "Lamento el inconveniente" in texto for de, texto in burbujas)
    assert burbujas[-2:] == [("vecino", textos.BOTON_HABLAR), ("bot", textos.DERIVADO_HABLAR)]
    assert f'hx-post="/derivaciones/{derivacion_id}/mensaje"' in d
    assert f'hx-post="/derivaciones/{derivacion_id}/terminar"' in d
    assert f'hx-get="/derivaciones/{derivacion_id}/chat?desde=' in d


def test_la_administracion_toma_la_conversacion(cliente_admin, db_path, post_csrf, bandeja_html):
    """Al escribirle, el mensaje sale al vecino como de la administración y el bot deja de contestar;
    lo que escribe el vecino aparece como nuevo en la bandeja y en el chat."""
    from eliseo.plataforma.db import get_conn

    derivacion_id = _pedido_de_hablar()
    r = post_csrf(cliente_admin, f"/derivaciones/{derivacion_id}/mensaje",
                  {"texto": "Hola Sofía, soy de la administración.", "grupo": ""}, headers=HX)
    assert r.status_code == 200
    assert r.text.lstrip().startswith('<section class="p-bandeja__conversacion" id="conversacion"')
    assert ("administracion", "Hola Sofía, soy de la administración.") in _burbujas(r.text)
    assert "Estás atendiendo esta conversación" in r.text
    (salida,) = [json.loads(f["mensaje_json"]) for f in get_conn().execute(
        "SELECT mensaje_json FROM outbox WHERE destino = 'vecino:+5491100000402'").fetchall()
        if json.loads(f["mensaje_json"]).get("de_la_administracion")]
    assert salida["texto"] == "Hola Sofía, soy de la administración."

    assert _vecino_escribe("gracias, ¿cuándo pueden venir?") == []   # el bot no contesta
    filas, _, _ = bandeja_html
    lista = cliente_admin.get("/?grupo=hablar").text
    assert "1 mensaje nuevo" in lista and "gracias, ¿cuándo pueden venir?" in lista

    # El sondeo trae solo si hay algo nuevo.
    ultimo = get_conn().execute("SELECT MAX(id) FROM mensajes_derivacion").fetchone()[0]
    assert cliente_admin.get(f"/derivaciones/{derivacion_id}/chat?desde={ultimo}", headers=HX).status_code == 204
    r = cliente_admin.get(f"/derivaciones/{derivacion_id}/chat?desde={ultimo - 1}", headers=HX)
    assert r.status_code == 200 and ("vecino", "gracias, ¿cuándo pueden venir?") in _burbujas(r.text)

    # Abrirlo lo marca como leído.
    cliente_admin.get(f"/?sel=derivacion-{derivacion_id}")
    assert "mensaje nuevo" not in cliente_admin.get("/?grupo=hablar").text
    assert "En conversación" in cliente_admin.get("/?grupo=hablar").text


def test_mensaje_vacio_no_se_manda(cliente_admin, db_path, post_csrf):
    derivacion_id = _pedido_de_hablar()
    r = post_csrf(cliente_admin, f"/derivaciones/{derivacion_id}/mensaje", {"texto": "  ", "grupo": ""}, headers=HX)
    assert 'class="c-field__error"' in r.text and "Estás atendiendo" not in r.text


def test_terminar_conversacion_devuelve_al_bot(cliente_admin, db_path, post_csrf, bandeja_html):
    from eliseo import textos

    derivacion_id = _pedido_de_hablar()
    post_csrf(cliente_admin, f"/derivaciones/{derivacion_id}/mensaje", {"texto": "Mañana va el plomero."}, headers=HX)
    r = post_csrf(cliente_admin, f"/derivaciones/{derivacion_id}/terminar", {"grupo": ""}, headers=HX)
    assert r.status_code == 200
    assert _toast(r) == "Conversación terminada: al vecino le vuelve a contestar el bot."
    filas, _, _ = bandeja_html
    assert f"derivacion-{derivacion_id}" not in filas(r.text)
    (respuesta,) = _vecino_escribe("gracias")
    assert respuesta.texto != textos.CONVERSACION_TERMINADA and respuesta.texto   # contesta el bot
