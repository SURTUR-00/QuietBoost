"""Íconos de la bandeja: luna (silencioso), sol (rendimiento); en gris si solo observa o está fijado."""
from PIL import Image, ImageDraw

BACKGROUND = "#0B1220"
COLORS = {"silencioso": "#2DD4BF", "rendimiento": "#F59E0B", "gris": "#94A3B8"}


def make_icon(mode="silencioso", muted=False, size=64):
    scale = 4
    big = size * scale
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=int(big * 0.22), fill=BACKGROUND)
    color = COLORS["gris"] if muted else COLORS.get(mode, COLORS["gris"])
    if mode == "rendimiento":
        # sol: disco + 8 rayos (gruesos para que se lean a 16 px)
        import math
        cx = cy = big * 0.5
        r = big * 0.19
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
        r_in, r_out, w = big * 0.27, big * 0.40, big * 0.075
        for i in range(8):
            a = math.pi / 4 * i
            ux, uy = math.cos(a), math.sin(a)
            px, py = -uy * w / 2, ux * w / 2
            x0, y0, x1, y1 = cx + ux * r_in, cy + uy * r_in, cx + ux * r_out, cy + uy * r_out
            d.polygon([(x0 + px, y0 + py), (x1 + px, y1 + py), (x1 - px, y1 - py), (x0 - px, y0 - py)], fill=color)
            d.ellipse([x1 - w / 2, y1 - w / 2, x1 + w / 2, y1 + w / 2], fill=color)  # puntas redondeadas
            d.ellipse([x0 - w / 2, y0 - w / 2, x0 + w / 2, y0 + w / 2], fill=color)
    else:
        # luna creciente: un círculo menos otro desplazado
        moon = Image.new("L", (big, big), 0)
        md = ImageDraw.Draw(moon)
        r = big * 0.34
        cx, cy = big * 0.50, big * 0.50
        md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        ox, oy = big * 0.17, -big * 0.12
        md.ellipse([cx - r + ox, cy - r + oy, cx + r + ox, cy + r + oy], fill=0)
        img.paste(Image.new("RGBA", (big, big), color), (0, 0), moon)
    return img.resize((size, size), Image.LANCZOS)


def save_ico(path):
    sizes = [16, 24, 32, 48, 64, 128, 256]
    make_icon("silencioso", size=256).save(path, sizes=[(s, s) for s in sizes])
