"""Textos fijos del bot (los que no escribe un LLM).

Tono: el de una persona de la administración que escribe por chat: cordial y cercano, pero profesional (sin "uf" ni "qué macana"). Frases cortas, voseo, sin contar
"datos que faltan" ni anunciar pasos internos. Eliseo se presenta como el asistente (no se hace pasar
por una persona), pero conversa como una.
"""

BOTON_RECLAMO = "Hacer un reclamo"
BOTON_REGLAMENTO = "Consultar el reglamento"
BOTON_EXPENSAS = "Mis expensas"
BOTON_HABLAR = "Hablar con la administración"
BOTON_SIN_FOTO = "No tengo foto"

BOTONES_INICIO = [BOTON_RECLAMO, BOTON_REGLAMENTO, BOTON_EXPENSAS, BOTON_HABLAR]

PEDIR_CONTACTO = (
    "Hola, soy Eliseo, el asistente de la administración de tu consorcio. "
    "Para saber de qué unidad sos, necesito tu número: tocá el botón para compartirlo."
)
TELEFONO_NO_REGISTRADO = (
    "Tu número no figura en el registro de ningún consorcio. "
    "Pedile a tu administración que te agregue y volvé a escribirme."
)
SALUDO = ("¡Hola, {nombre}! Soy Eliseo, el asistente de {administracion}. Ya sé que sos del {unidad}, así que "
          "contame qué necesitás: puedo tomarte un reclamo o responderte dudas del reglamento o de tus expensas.")
DERIVADO_SIN_FUENTE = (
    "Eso no lo encontré en el reglamento ni en las actas, y prefiero no contestarte sin estar seguro. "
    "Ya se lo pasé a la administración y te responden por acá."
)
DERIVADO_HABLAR = "Perfecto, le aviso a la administración para que te escriba una persona por acá."
YA_DERIVADO_HABLAR = ("Ya le avisé a la administración que querés hablar con alguien. Te van a escribir por "
                      "acá apenas puedan.")
# Queja contra la administración (spec quejas-administracion): sin discutir ni defenderla.
QUEJA_DERIVADA = ("Entiendo tu malestar y lamento que te sientas así. Le pasé tu mensaje a la administración "
                  "para que te escriba una persona por acá.")
QUEJA_YA_DERIVADA = ("Entiendo tu malestar. La administración ya tiene tu pedido de hablar con una persona y "
                     "le sumé este mensaje. Te van a escribir por acá apenas puedan.")
REPREGUNTA = ("Perdón, no te entendí bien. ¿Me lo contás de otra forma? Te puedo ayudar con un reclamo, el "
              "reglamento o tus expensas.")
DERIVADO_NO_ENTENDIDO = (
    "Perdón, no logro entenderte. Le pasé tu mensaje a la administración para que te responda una persona."
)
URGENCIA = (
    "Esto parece una urgencia: ya le avisé a la administración. Si hay riesgo para alguien, "
    "llamá ahora: {telefono_emergencias}."
)
CASO_REGISTRADO = (
    "Listo, quedó registrado como reclamo #{caso_id}. La administración lo revisa y te escribo por acá "
    "apenas tenga una respuesta."
)
# El vecino se suma a un reclamo que ya reportó otro vecino (spec agrupamiento): nunca se dice quién.
CASO_AGRUPADO = (
    "Listo, quedó registrado como reclamo #{caso_id}. Ya nos habían avisado de este problema y la "
    "administración lo está revisando: te escribo por acá apenas tenga una respuesta."
)

# Tocó «Hacer un reclamo» sin contar todavía qué pasa.
PEDIR_PROBLEMA = "Claro, contame qué pasa y dónde, así lo registro para la administración."

# Cuando arranca un reclamo, antes de la primera pregunta.
ACUSE_RECLAMO = "Lamento el inconveniente. Te ayudo a registrar el reclamo para la administración."

PREGUNTAS_RECLAMO = {
    "ambiente": "¿En qué parte es? Por ejemplo, el baño, la cocina o un lugar común como el palier.",
    "foto": "¿Me podés mandar una foto? Así la administración lo ve mejor. Si no tenés, avisame y seguimos.",
    "desde_cuando": "¿Más o menos desde cuándo pasa?",
    "gotea": "¿Llega a gotear o por ahora es una mancha?",
}

# Pide ayuda para algo ilegal o para dañar a alguien: no se contesta.
PEDIDO_INAPROPIADO = ("Con eso no te puedo ayudar. Si pasó algo grave o hay alguien en peligro, llamá ya al 911. "
                      "Para cualquier otra cosa del edificio, escribime.")

# Cuando el vecino vuelve después de una charla y había un reclamo a medio cargar.
RETOMAR_RECLAMO = "Sigo con tu reclamo:"

# Charla sin pedido concreto (saludos, gracias, despedidas), cuando no la responde el LLM.
CHARLA = {
    "saludo": "¡Hola, {nombre}! ¿En qué te puedo ayudar?",
    "gracias": "¡De nada, {nombre}! Cualquier cosa, escribime.",
    "despedida": "¡Que andes bien, {nombre}! Cualquier cosa, escribime por acá.",
    "ok": "Perfecto. Si necesitás algo más, avisame.",
}

# Seguimiento: el vecino pregunta por sus reclamos o pedidos.
SEGUIMIENTO_SIN_NADA = ("No tengo ningún reclamo ni pedido tuyo abierto en este momento. ¿Querés contarme "
                        "algo para registrarlo?")
SEGUIMIENTO_CIERRE = ("Apenas la administración responda te escribo por acá. Si es urgente, tocá «Hablar con la "
                      "administración» y le pido a alguien que te contacte.")

# Atención humana (eliseo/atencion.py).
CONVERSACION_TERMINADA = ("La administración dio por terminada la conversación. Si necesitás algo más, escribime "
                          "por acá y te ayudo.")
# Al chat de avisos de la administración, por cada mensaje del vecino mientras lo atiende una persona.
AVISO_MENSAJE_VECINO = "💬 {nombre} ({unidad}) te escribió:\n«{texto}»\nRespondele desde la bandeja del panel."
