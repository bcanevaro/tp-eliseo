"""Salida del Intake + Router (LLM step)."""
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from eliseo.schemas.canal import Adjunto


class Intent(str, Enum):
    REGLAMENTO = "REGLAMENTO"
    GASTOS = "GASTOS"
    RECLAMO = "RECLAMO"
    CONVIVENCIA = "CONVIVENCIA"  # queja contra otra unidad que se le avisa directo (eliseo/convivencia.py)
    SEGUIMIENTO = "SEGUIMIENTO"  # pregunta por sus reclamos o pedidos ("¿cuándo me responden?")
    CHARLA = "CHARLA"  # saludo, gracias, despedida, "ok": se contesta corto, sin pedido
    PROVEEDOR = "PROVEEDOR"  # "¿a quién llamo?" por algo de su unidad: el teléfono del proveedor del edificio
    UNKNOWN = "UNKNOWN"


class CampoReclamo(str, Enum):
    AMBIENTE = "ambiente"
    FOTO = "foto"
    DESDE_CUANDO = "desde_cuando"
    GOTEA = "gotea"


# Palabras que hacen que "¿gotea o es una mancha?" tenga sentido: solo se pregunta en problemas de agua.
_PALABRAS_AGUA = ("humed", "filtra", "gote", "llueve", "lluev", "mancha", "agua", "cano", "caño", "perdida", "pérdida",
                  "moho", "hongo", "inund", "mojad")


class ReclamoBorrador(BaseModel):
    ambiente: str | None = Field(default=None, description="Dónde está el problema, p. ej. 'baño' o 'palier'")
    descripcion: str = Field(default="", description="El problema en palabras del vecino")
    desde_cuando: str | None = None
    gotea: bool | None = Field(default=None, description="Solo para problemas de agua o humedad")
    fotos: list[Adjunto] = Field(default_factory=list)
    sin_foto: bool = Field(default=False, description="True si el vecino dijo que no tiene o no puede mandar foto")
    # Los maneja el código mientras pregunta (no los completa el LLM).
    ultima_pregunta: CampoReclamo | None = Field(default=None, description="No completar")
    omitidos: list[CampoReclamo] = Field(default_factory=list, description="No completar")

    def es_de_agua(self) -> bool:
        t = f"{self.descripcion} {self.ambiente or ''}".lower()
        return any(p in t for p in _PALABRAS_AGUA)

    def faltantes(self) -> list[CampoReclamo]:
        """Campos del checklist que todavía faltan, en el orden en que se piden. La foto se puede
        saltear ("no tengo") y lo del goteo solo se pregunta si el problema es de agua."""
        faltan = []
        if not self.ambiente:
            faltan.append(CampoReclamo.AMBIENTE)
        if not self.fotos and not self.sin_foto:
            faltan.append(CampoReclamo.FOTO)
        if not self.desde_cuando:
            faltan.append(CampoReclamo.DESDE_CUANDO)
        if self.gotea is None and self.es_de_agua() and CampoReclamo.GOTEA not in self.omitidos:
            faltan.append(CampoReclamo.GOTEA)
        return faltan

    def completar(self, otro: "ReclamoBorrador") -> "ReclamoBorrador":
        """Combina con lo extraído de un mensaje posterior: lo nuevo no pisa lo ya cargado."""
        return ReclamoBorrador(
            ambiente=self.ambiente or otro.ambiente,
            descripcion=" ".join(x for x in (self.descripcion, otro.descripcion) if x).strip(),
            desde_cuando=self.desde_cuando or otro.desde_cuando,
            gotea=self.gotea if self.gotea is not None else otro.gotea,
            fotos=[*self.fotos, *otro.fotos],
            sin_foto=self.sin_foto or otro.sin_foto,
            ultima_pregunta=self.ultima_pregunta,
            omitidos=[*self.omitidos, *(o for o in otro.omitidos if o not in self.omitidos)],
        )


TipoConvivencia = Literal["ruido", "objetos_pasillo", "agua_balcon", "cochera"]


class QuejaConvivencia(BaseModel):
    """Una queja de convivencia contra otra unidad: los únicos 4 casos que se le avisan directo a esa
    unidad, sin pasar por la administración (hasta el tope de avisos; spec convivencia)."""

    tipo: TipoConvivencia = Field(description=(
        "ruido (música, fiesta, gritos, golpes, perro que ladra o llora), objetos_pasillo (bicicletas, bolsas, "
        "basura o cajas en el pasillo o el palier), agua_balcon (agua que cae del balcón: riego, goteo del aire "
        "acondicionado, ropa que chorrea) o cochera (auto mal estacionado que bloquea a otro)"))
    unidad: str | None = Field(default=None, description=(
        "La unidad de la que viene, como la dice el vecino (p. ej. '4°B', 'el de arriba', 'el cuarto piso', o el "
        "nombre de quien vive ahí: 'la de Valeria Soto', 'los Vidal'); null si no la dice"))
    descripcion: str = Field(default="", description="La queja en palabras del vecino")
    # Lo arma el código mientras pregunta la unidad (no lo completa el LLM).
    piso: int | None = Field(default=None, description="No completar")
    depto: str | None = Field(default=None, description="No completar")
    preguntas: int = Field(default=0, description="No completar")
    nombre: str | None = Field(default=None, description="No completar")  # un nombre de varias unidades


class PedidoProveedor(BaseModel):
    """El vecino pregunta a quién llamar por algo de su propia unidad (change proveedores-y-presupuestos).
    El teléfono lo pone el código con los proveedores del edificio, nunca el LLM."""

    rubro: str | None = Field(default=None, description=(
        "El rubro del proveedor que necesita, uno de: Aire acondicionado, Plomería, Gas, Electricidad, "
        "Cerrajería, Ascensores, Portero eléctrico, Impermeabilización, Albañilería y pintura, Vidriería, "
        "Fumigación, Electrodomésticos, Limpieza, Otro; null si no se sabe"))
    descripcion: str = Field(default="", description="Lo que se le rompió, en palabras del vecino")


class ResultadoIntake(BaseModel):
    intent: Intent
    multi: list[Intent] = Field(default_factory=list, description="Otros temas del mismo mensaje")
    campos_faltantes: list[CampoReclamo] = Field(default_factory=list)
    urgencia: bool = Field(default=False, description="Riesgo para personas o el edificio")
    pregunta_reescrita: str | None = Field(
        default=None, description="La consulta en lenguaje de reglamento o de liquidación"
    )
    reclamo: ReclamoBorrador | None = None
    reclamo_distinto: bool = Field(default=False, description=(
        "True si hay un reclamo en curso y este mensaje describe un problema distinto (no es un dato del anterior)"))
    convivencia: QuejaConvivencia | None = None
    proveedor: PedidoProveedor | None = Field(default=None, description=(
        "Solo para PROVEEDOR: el rubro y lo que se le rompió"))
    inapropiado: bool = Field(default=False, description=(
        "True si pide ayuda o información para algo ilegal o para dañar a alguien (deshacerse de un cadáver, "
        "conseguir drogas o armas, lastimar o envenenar a una persona o animal, robar, dañar la propiedad de otro)"))
    respuesta: str | None = Field(default=None, description=(
        "Solo para CHARLA: una respuesta corta y cordial (saludo, de nada, chau); null en los demás intents"))

    @model_validator(mode="after")
    def _coherencia(self) -> "ResultadoIntake":
        # multi no repite el intent principal ni trae duplicados, UNKNOWN ni CHARLA ("hola, se me llueve
        # el baño" es un reclamo: el saludo no se contesta aparte).
        if self.intent is Intent.CHARLA and [i for i in self.multi if i not in (Intent.UNKNOWN, Intent.CHARLA)]:
            self.intent, self.multi = self.multi[0], self.multi[1:]
        # Un reclamo es del edificio o tiene dudas de quién paga: no se le pasa además un proveedor
        # para que lo contrate el vecino (change proveedores-y-presupuestos).
        if Intent.RECLAMO in (self.intent, *self.multi) and Intent.PROVEEDOR in (self.intent, *self.multi):
            resto = [i for i in (self.intent, *self.multi) if i is not Intent.PROVEEDOR]
            self.intent, self.multi, self.proveedor = resto[0], resto[1:], None
        vistos = {self.intent}
        multi = []
        for i in self.multi:
            if i not in vistos and i not in (Intent.UNKNOWN, Intent.CHARLA):
                multi.append(i)
                vistos.add(i)
        self.multi = multi
        if Intent.RECLAMO in vistos and self.reclamo is None:
            raise ValueError("un intake con RECLAMO tiene que traer el reclamo extraído")
        if Intent.CONVIVENCIA in vistos and self.convivencia is None:
            raise ValueError("un intake con CONVIVENCIA tiene que traer la queja extraída")
        if Intent.PROVEEDOR in vistos and self.proveedor is None:
            self.proveedor = PedidoProveedor()  # el rubro lo busca el código en el texto
        return self

    def intents(self) -> list[Intent]:
        return [self.intent, *self.multi]
