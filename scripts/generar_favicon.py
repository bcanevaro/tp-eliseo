"""Genera los favicons PNG e ICO del panel a partir del mismo dibujo que static/img/favicon.svg.

    python scripts/generar_favicon.py

El SVG es el que usan los navegadores modernos; favicon.ico (16, 32 y 48 px) es para los que piden
/favicon.ico por su cuenta y apple-touch-icon.png (180 px) para guardar el panel en el inicio del celular.
"""
from pathlib import Path

from PIL import Image, ImageDraw

DIR_IMG = Path(__file__).resolve().parents[1] / "eliseo" / "web" / "static" / "img"
VIOLETA = (0x6D, 0x35, 0xE8, 255)
BLANCO = (255, 255, 255, 255)
# El ícono "marca" (components/icon.html), en coordenadas de 24 x 24.
TRAZOS = [[(6, 21), (6, 5), (12, 3), (18, 5), (18, 21)], [(10, 9), (14, 9)], [(10, 13), (14, 13)],
          [(10, 17), (14, 17)]]


def dibujar(lado: int, radio: float = 8 / 32) -> Image.Image:
    """El favicon de `lado` px, dibujado 8 veces más grande y achicado para suavizar los bordes."""
    grande = lado * 8
    img = Image.new("RGBA", (grande, grande), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, grande - 1, grande - 1), radius=int(grande * radio), fill=VIOLETA)
    escala, margen = grande / 32 * 0.75, grande / 32 * 7
    ancho = max(1, round(2.4 * escala))
    for trazo in TRAZOS:
        puntos = [(margen + x * escala, margen + y * escala) for x, y in trazo]
        d.line(puntos, fill=BLANCO, width=ancho, joint="curve")
        for x, y in (puntos[0], puntos[-1]):   # puntas redondeadas
            d.ellipse((x - ancho / 2, y - ancho / 2, x + ancho / 2, y + ancho / 2), fill=BLANCO)
    return img.resize((lado, lado), Image.LANCZOS)


def main() -> None:
    DIR_IMG.mkdir(parents=True, exist_ok=True)
    dibujar(256).save(DIR_IMG / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    # En el inicio del iPhone el sistema redondea las esquinas: va sin transparencia.
    dibujar(180, radio=0).save(DIR_IMG / "apple-touch-icon.png")
    print("Listo:", ", ".join(p.name for p in sorted(DIR_IMG.iterdir())))


if __name__ == "__main__":
    main()
