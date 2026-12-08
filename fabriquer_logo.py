"""Logo d'Arcadia : « Aube Epuree » — anneau lumineux cyan-violet au-dessus d'un dock sobre.

Dessine a 1024 px puis reduit (lissage propre) : arcadia.png + barre.ico (16 a 256 px).
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ICI = Path(__file__).parent
S = 1024


def degrade_vertical(taille, haut, bas):
    w, h = taille
    img = Image.new("RGBA", taille)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(haut, bas)) + (255,))
    return img


def degrade_horizontal(taille, gauche, droite):
    w, h = taille
    img = Image.new("RGBA", taille)
    d = ImageDraw.Draw(img)
    for x in range(w):
        t = x / max(1, w - 1)
        d.line([(x, 0), (x, h)], fill=tuple(int(a + (b - a) * t) for a, b in zip(gauche, droite)) + (255,))
    return img


def masque_rond(taille, boite, rayon):
    m = Image.new("L", taille, 0)
    ImageDraw.Draw(m).rounded_rectangle(boite, radius=rayon, fill=255)
    return m


def lueur(img, rayon, force=1.0):
    flou = img.filter(ImageFilter.GaussianBlur(rayon))
    if force != 1.0:
        a = flou.getchannel("A").point(lambda v: min(255, int(v * force)))
        flou.putalpha(a)
    return flou


logo = Image.new("RGBA", (S, S), (0, 0, 0, 0))

# Fond : carre arrondi nuit obsidienne sobre.
fond = degrade_vertical((S, S), (22, 27, 40), (10, 13, 22))
logo.paste(fond, (0, 0), masque_rond((S, S), (48, 48, S - 48, S - 48), 220))

# Bordure discrete du carre arrondi.
cadre = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(cadre).rounded_rectangle((48, 48, S - 48, S - 48), radius=220, outline=(48, 62, 86, 220), width=10)
logo.alpha_composite(cadre)

# Arche / anneau lumineux cyan -> violet derriere le dock.
anneau_masque = Image.new("L", (S, S), 0)
am = ImageDraw.Draw(anneau_masque)
cx, cy, r_ext, r_int = S // 2, 435, 250, 206
am.ellipse((cx - r_ext, cy - r_ext, cx + r_ext, cy + r_ext), fill=255)
am.ellipse((cx - r_int, cy - r_int, cx + r_int, cy + r_int), fill=0)
# Coupe proprement le bas sous la barre du dock.
am.rectangle((0, 620, S, S), fill=0)

anneau = degrade_horizontal((S, S), (46, 230, 200), (168, 120, 255))
anneau.putalpha(anneau_masque)
logo.alpha_composite(lueur(anneau, 32, 0.75))
logo.alpha_composite(anneau)

# Dock sobre en bas : pilule verre sombre avec trois pastilles lumineuses.
dock_boite = (180, 600, S - 180, 760)
dock = Image.new("RGBA", (S, S), (0, 0, 0, 0))
dock_fond = degrade_vertical((S, S), (32, 40, 58), (18, 22, 34))
dock.paste(dock_fond, (0, 0), masque_rond((S, S), dock_boite, 80))

# Liseré discret du dock.
dock_bord = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(dock_bord).rounded_rectangle(dock_boite, radius=80, outline=(120, 160, 200, 140), width=6)
dock.alpha_composite(dock_bord)

# Trois points lumineux (cyan, bleu clair, violet).
for i, coul in enumerate(((46, 230, 200), (130, 195, 255), (168, 120, 255))):
    px = 362 + i * 150
    py = 680
    pt = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(pt).ellipse((px - 26, py - 26, px + 26, py + 26), fill=coul + (255,))
    dock.alpha_composite(lueur(pt, 16, 0.9))
    dock.alpha_composite(pt)

logo.alpha_composite(dock)

logo = logo.resize((512, 512), Image.LANCZOS)
logo.save(ICI / "arcadia.png")
logo.save(ICI / "barre.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("logo ok")
