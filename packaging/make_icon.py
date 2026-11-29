"""Génère l'icône de l'application (PNG 1024 px) : python packaging/make_icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
S = 1024


def main():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # fond : carré arrondi avec dégradé corail (format des icônes macOS : marge de ~10 %)
    m = 100
    grad = Image.new("RGBA", (S, S))
    top, bot = (244, 110, 82), (205, 55, 43)
    for y in range(S):
        t = y / S
        c = tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)) + (255,)
        ImageDraw.Draw(grad).line([(0, y), (S, y)], fill=c)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([m, m, S - m, S - m], radius=185, fill=255)
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([m, m + 14, S - m, S - m + 14], radius=185, fill=(0, 0, 0, 90))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(18)))
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # feuille blanche avec coin replié
    x0, y0, x1, y1, fold = 300, 230, 724, 790, 120
    d.polygon([(x0, y0), (x1 - fold, y0), (x1, y0 + fold), (x1, y1), (x0, y1)], fill=(255, 255, 255, 255))
    d.polygon([(x1 - fold, y0), (x1 - fold, y0 + fold), (x1, y0 + fold)], fill=(250, 200, 188, 255))
    # lignes de texte
    for i, w in enumerate((230, 280, 300, 200)):
        yy = 330 + i * 55
        d.rounded_rectangle([x0 + 60, yy, x0 + 60 + w, yy + 22], radius=11, fill=(226, 230, 238, 255))
    # bandeau « PDF »
    font = ImageFont.truetype(str(ROOT / "pdfatelier/resources/fonts/DejaVuSans-Bold.ttf"), 150)
    d.rounded_rectangle([250, 580, 774, 750], radius=34, fill=(31, 36, 51, 255))
    tw = d.textlength("PDF", font=font)
    d.text(((S - tw) / 2, 583), "PDF", font=font, fill=(255, 255, 255, 255))
    out = ROOT / "pdfatelier/resources/icons/app.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(out)


if __name__ == "__main__":
    main()
