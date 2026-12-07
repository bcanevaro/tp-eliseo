"""Archivos originales de los documentos que suben las administraciones (design D6) y fotos de
los reclamos que llegan por Telegram.

Con Supabase configurado (SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY) van al bucket privado
`documentos` de Supabase Storage; si no, a `data/archivos/`. La ruta guardada en la base empieza
con `storage:` o `local:` para saber de dónde leerla aunque cambie la configuración.

Las fotos van al mismo bucket bajo `fotos/`. Así el bot y el panel pueden correr en máquinas
distintas (deploy en la nube): el bot sube la foto y el panel la lee de Storage. Sin Supabase,
quedan en `data/fotos/` y su ruta es la del archivo (como antes).
"""
import functools
import re
from pathlib import Path

from eliseo.config import DATA_DIR, env, supabase_url

BUCKET = "documentos"


def _con_storage() -> bool:
    return bool(supabase_url() and env("SUPABASE_SERVICE_ROLE_KEY", default=""))


@functools.cache
def _storage():
    """Un cliente por proceso: crear el bucket se chequea una vez, no en cada foto que pide el panel."""
    from supabase import create_client

    cliente = create_client(supabase_url(), env("SUPABASE_SERVICE_ROLE_KEY"))
    if not any(b.name == BUCKET for b in cliente.storage.list_buckets()):
        cliente.storage.create_bucket(BUCKET, options={"public": False})
    return cliente.storage.from_(BUCKET)


def _seguro(nombre: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", nombre or "documento.md")[:80]


def guardar(consorcio_id: str, doc_id: int, nombre: str, contenido: bytes) -> str:
    """Guarda el original y devuelve la ruta para la base."""
    relativa = f"{consorcio_id}/{doc_id}-{_seguro(nombre)}"
    if _con_storage():
        mime = "application/pdf" if contenido[:5] == b"%PDF-" else "text/markdown"
        _storage().upload(relativa, contenido, {"content-type": mime, "upsert": "true"})
        return f"storage:{relativa}"
    destino = dir_local() / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return f"local:{relativa}"


def guardar_presupuesto(consorcio_id: str, caso_id: int, nombre: str, contenido: bytes, mime: str) -> str:
    """Guarda el archivo de un presupuesto (PDF o imagen; change proveedores-y-presupuestos) y devuelve
    la ruta para la base, como `guardar`. El nombre lleva un sufijo al azar: dos presupuestos del mismo
    caso con el mismo nombre de archivo no se pisan."""
    import secrets

    relativa = f"{consorcio_id}/presupuestos/{caso_id}-{secrets.token_hex(4)}-{_seguro(nombre)}"
    if _con_storage():
        _storage().upload(relativa, contenido, {"content-type": mime, "upsert": "true"})
        return f"storage:{relativa}"
    destino = dir_local() / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return f"local:{relativa}"


def leer(ruta: str) -> bytes:
    origen, _, relativa = ruta.partition(":")
    if origen == "storage":
        return _storage().download(relativa)
    if origen == "local":
        return (dir_local() / relativa).read_bytes()
    raise ValueError(f"Ruta de archivo desconocida: {ruta}")


def dir_local() -> Path:
    """ELISEO_ARCHIVOS_DIR la cambian los tests (un directorio temporal)."""
    return Path(env("ELISEO_ARCHIVOS_DIR", default=str(DATA_DIR / "archivos")))


FOTOS_DIR = DATA_DIR / "fotos"


def guardar_foto(nombre: str, contenido: bytes, mime: str = "image/jpeg") -> str:
    """Guarda la foto de un reclamo y devuelve la ruta para `Adjunto.ruta_local`."""
    nombre = _seguro(nombre)
    if _con_storage():
        relativa = f"fotos/{nombre}"
        _storage().upload(relativa, contenido, {"content-type": mime, "upsert": "true"})
        return f"storage:{relativa}"
    FOTOS_DIR.mkdir(parents=True, exist_ok=True)
    destino = FOTOS_DIR / nombre
    destino.write_bytes(contenido)
    return str(destino)


def foto_disponible(ruta: str | None) -> bool:
    """Sin ir a la red: las de Storage se dan por disponibles; las locales, si el archivo está."""
    if not ruta:
        return False
    return ruta.startswith("storage:") or Path(ruta).is_file()


def leer_foto(ruta: str | None) -> bytes | None:
    """Los bytes de la foto, o None si no está (archivo borrado, Storage sin configurar…)."""
    if not ruta:
        return None
    try:
        if ruta.startswith("storage:"):
            return _storage().download(ruta.partition(":")[2])
        archivo = Path(ruta)
        return archivo.read_bytes() if archivo.is_file() else None
    except Exception:  # noqa: BLE001 — para el panel, una foto que no se puede leer no existe
        return None
