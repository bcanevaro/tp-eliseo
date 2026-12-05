"""El reclamo registrado y su máquina de estados."""
from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from eliseo.schemas.intake import ReclamoBorrador


class EstadoCaso(str, Enum):
    INCOMPLETO = "INCOMPLETO"
    REGISTRADO = "REGISTRADO"
    # Adherente de un grupo (spec agrupamiento): no corre su análisis, se resuelve con el principal.
    AGRUPADO = "AGRUPADO"
    EN_ANALISIS = "EN_ANALISIS"
    PENDIENTE_APROBACION = "PENDIENTE_APROBACION"
    APROBADO = "APROBADO"
    RECHAZADO = "RECHAZADO"
    CERRADO = "CERRADO"


# Única fuente de verdad de las transiciones válidas.
TRANSICIONES: dict[EstadoCaso, set[EstadoCaso]] = {
    EstadoCaso.INCOMPLETO: {EstadoCaso.REGISTRADO, EstadoCaso.CERRADO},
    EstadoCaso.REGISTRADO: {EstadoCaso.EN_ANALISIS, EstadoCaso.AGRUPADO},
    EstadoCaso.EN_ANALISIS: {EstadoCaso.PENDIENTE_APROBACION},
    # Agrupar a mano un caso que ya tenía dictamen: queda como adherente del otro.
    EstadoCaso.PENDIENTE_APROBACION: {EstadoCaso.APROBADO, EstadoCaso.RECHAZADO, EstadoCaso.AGRUPADO},
    # Se separa (vuelve a analizarse o a su dictamen pendiente) o sigue la decisión del principal.
    EstadoCaso.AGRUPADO: {EstadoCaso.REGISTRADO, EstadoCaso.PENDIENTE_APROBACION, EstadoCaso.APROBADO,
                          EstadoCaso.RECHAZADO, EstadoCaso.CERRADO},
    # Un rechazo puede reclasificarse y volver a analizarse, o cerrarse con la decisión manual.
    EstadoCaso.RECHAZADO: {EstadoCaso.EN_ANALISIS, EstadoCaso.CERRADO},
    EstadoCaso.APROBADO: {EstadoCaso.CERRADO},
    EstadoCaso.CERRADO: set(),
}


class TransicionInvalida(ValueError):
    pass


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


class Caso(BaseModel):
    caso_id: int | None = Field(default=None, description="Lo asigna la base al registrar")
    consorcio_id: str
    unidad_id: str
    reclamo: ReclamoBorrador
    estado: EstadoCaso = EstadoCaso.INCOMPLETO
    grupo_id: int | None = Field(default=None, description="Grupo de la misma problemática (spec agrupamiento)")
    creado: datetime = Field(default_factory=_ahora)
    actualizado: datetime = Field(default_factory=_ahora)

    def transicionar(self, nuevo: EstadoCaso) -> "Caso":
        """Devuelve el caso en el nuevo estado; lanza TransicionInvalida si no está permitido."""
        if nuevo not in TRANSICIONES[self.estado]:
            raise TransicionInvalida(f"{self.estado.value} → {nuevo.value} no es una transición válida")
        return self.model_copy(update={"estado": nuevo, "actualizado": _ahora()})


TipoGrupo = Literal["reclamo", "urgencia", "sin_fuente"]


class DecisionAgrupado(BaseModel):
    """Salida del Agrupador (spec agrupamiento): a qué grupo abierto se suma un reporte, o a ninguno."""
    grupo_id: int | None = Field(default=None, description="Id de uno de los candidatos, o null si no es el mismo problema")
    alcance: Literal["comun", "unidad"] | None = Field(
        default=None, description="Solo reclamos: 'comun' si es de un espacio o servicio común, 'unidad' si es de la unidad")
    confianza: float = Field(ge=0, le=1, description="Qué tan seguro es que es la misma problemática")
    motivo: str = Field(default="", description="Por qué, en una oración")
