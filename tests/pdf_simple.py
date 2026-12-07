"""Un PDF mínimo con texto, armado a mano para los tests (sin dependencias para escribir PDF)."""
from __future__ import annotations


def _escapar(linea: str) -> bytes:
    return linea.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def pdf_con_texto(paginas: list[list[str]]) -> bytes:
    """Un PDF con una página por lista de líneas (Helvetica, WinAnsiEncoding: admite tildes y ñ)."""
    objetos: list[bytes] = []
    n_paginas = len(paginas)
    # 1 catálogo, 2 páginas, 3 fuente, después (página, contenido) por cada una.
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n_paginas))
    objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objetos.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_paginas} >>".encode())
    objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for i, lineas in enumerate(paginas):
        flujo = b"BT /F1 10 Tf 12 TL 40 800 Td " + b" ".join(b"(" + _escapar(l) + b") Tj T*" for l in lineas) + b" ET"
        objetos.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >>"
                       f" /Contents {5 + 2 * i} 0 R >>".encode())
        objetos.append(f"<< /Length {len(flujo)} >>\nstream\n".encode() + flujo + b"\nendstream")
    salida = bytearray(b"%PDF-1.4\n")
    posiciones = []
    for n, obj in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += f"{n} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    for pos in posiciones:
        salida += f"{pos:010d} 00000 n \n".encode()
    salida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(salida)
