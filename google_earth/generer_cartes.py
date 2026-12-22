#!/usr/bin/env python3
"""Génère les cartes recto/verso en SVG : gabarits + CSV + dossier d'images.

    pip install pillow fonttools
    python generer_cartes.py --csv sommets_france.csv --images images --sortie cartes

Avec --pdf (pip install playwright && playwright install chromium), génère aussi
cartes_a4.pdf : planches de 12 cartes, à imprimer à 100 % en recto verso, retournement sur le bord long.
"""
import argparse, base64, csv, io, json, re, tempfile, unicodedata
from html import escape, unescape
from itertools import combinations
from pathlib import Path

from fontTools.misc.transform import Identity
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageOps

ICI = Path(__file__).resolve().parent

# Champ de la carte -> nom de la colonne dans le CSV
COLONNES = {
    "nom": "nom", "altitude": "altitude", "latitude": "latitude", "longitude": "longitude",
    "massif": "massif", "region": "massif_parent",
    "difficile": "difficile",  # 1 = ruban « difficile »
    "info": "info",  # facultatif : une phrase au verso, sur LIGNES_INFO lignes au plus
    "image": "image",  # facultatif : à défaut, le nom en minuscules sans accents (mont-blanc.jpg)
}
# bandeau, massif et carte de France, coordonnées et point sur la carte ; le reste du texte est blanc
FOND, ACCENT, LIEU = "#1d3f8f", "#a9c8ff", "#ffd34d"
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
FENETRES = {"recto": (652, 552), "verso": (652, 372)}  # zone photo de chaque face, en px du gabarit
CARTE, FOND_PERDU = 66, 1  # mm : carte finie, et débord de couleur autour du bloc de cartes
PAGE, NB_COLONNES, NB_RANGEES = (210, 297), 3, 4  # planche A4, en mm
LARGEUR_TEXTE = 612  # px dans le gabarit (carte = 700 px = CARTE mm)
CORPS_INFO, LARGEUR_INFO, LIGNES_INFO = 28, (360, 415), 3  # px : la phrase tient à gauche de la carte de France
POLICES = {
    ("League Gothic", "400"): "LeagueGothic-400.woff",
    ("Barlow Semi Condensed", "500"): "BarlowSemiCondensed-500.woff",
    ("Barlow Semi Condensed", "600"): "BarlowSemiCondensed-600.woff",
}
POLICES = {k: TTFont(ICI / "polices" / f) for k, f in POLICES.items()}


def slug(texte):
    t = unicodedata.normalize("NFKD", texte.replace("’", "'")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def glyphes(texte, police):
    """Paires (glyphe, avance), l'avance étant en fraction du corps."""
    cmap, hmtx, em = police.getBestCmap(), police["hmtx"], police["head"].unitsPerEm
    for c in texte:
        code = 32 if c.isspace() else ord(c)
        if code not in cmap:
            raise ValueError(f"caractère absent de la police : {c!r} dans {texte!r}")
        yield cmap[code], hmtx[cmap[code]][0] / em


def taille_ajustee(texte, police, maxi, largeur=LARGEUR_TEXTE):
    return min(maxi, largeur / sum(a for _, a in glyphes(texte, police)))


def justifier(texte, police, corps, largeur, maxi):
    """Texte justifié sur maxi lignes au plus : [(ligne, écart à ajouter à chaque espace)], la dernière ligne restant
    à gauche. Retient la coupe et la largeur (min, max) qui étirent le moins les espaces ;
    les insécables ne sont ni coupées ni étirées."""
    texte = re.sub(r" (?=[:;!?»])|(?<=«) |(?<=\d) (?=\d{3}\b|k?m\b)", "\u00a0", texte)
    mots = texte.split(" ")
    for n in range(1, maxi + 1):
        coupes = []
        for c in combinations(range(1, len(mots)), n - 1):
            lignes = [mots[a:b] for a, b in zip((0, *c), (*c, len(mots)))]
            longueurs = [corps * sum(a for _, a in glyphes(" ".join(l), police)) for l in lignes]
            if max(longueurs) <= largeur[1] and all(len(l) > 1 for l in lignes[:-1]):
                bloc = max(largeur[0], *longueurs)
                ecarts = [(bloc - v) / (len(l) - 1) for v, l in zip(longueurs, lignes[:-1])] + [0]
                coupes.append((max(ecarts), [(" ".join(l), e) for l, e in zip(lignes, ecarts)]))
        if coupes:
            return min(coupes)[1] + [("", 0)] * (maxi - n)
    raise ValueError(f"info trop longue (plus de {maxi} lignes) : {texte!r}")


def vectoriser(svg):
    """Remplace chaque <text> par son tracé : rendu identique partout, sans police à installer."""
    def tracer(m):
        att = dict(re.findall(r'([\w-]+)="([^"]*)"', m[1]))
        texte = unescape(m[2])
        police = POLICES[att["font-family"], att["font-weight"]]
        x, y, corps = float(att["x"]), float(att["y"]), float(att["font-size"])
        jeu, pen = police.getGlyphSet(), SVGPathPen(police.getGlyphSet(), ntos=lambda v: f"{v:.2f}")
        k = corps / police["head"].unitsPerEm
        ecart = float(att.get("word-spacing", 0))
        for c, (nom, avance) in zip(texte, glyphes(texte, police)):
            jeu[nom].draw(TransformPen(pen, Identity.translate(x, y).scale(k, -k)))
            x += avance * corps + (ecart if c == " " else 0)
        return f'<path aria-label="{escape(texte)}" fill="{att["fill"]}" d="{pen.getCommands()}"/>'
    return re.sub(r"<text ([^>]*)>(.*?)</text>", tracer, svg, flags=re.S)


def position(lat, lon):
    """Coordonnées sur la carte de France du gabarit, où la Corse est agrandie 1.7 fois."""
    x, y = (lon + 5.3) * .688 * 18.6 + 4, (51.3 - lat) * 18.6 + 4
    if lon > 8.3 and lat < 43.2:
        x, y = 1.7 * x + -124.14, 1.7 * y + -134.29
    return x, y


def recadrer(img, fenetre, x, y, zoom=1):
    """Cadre à la forme de la fenêtre, pris dans la photo d'origine.
    x, y : centre voulu du cadre, en % de la photo (0 = gauche / haut, 100 = droite / bas).
    zoom : 1 = plus grand cadre possible, 1.5 = cadre 1,5 fois plus petit. Le cadre ne sort jamais de la photo."""
    ratio = fenetre[0] / fenetre[1]
    larg, haut = min(img.width, img.height * ratio) / zoom, min(img.height, img.width / ratio) / zoom
    x = min(max(x / 100 * img.width - larg / 2, 0), img.width - larg)
    y = min(max(y / 100 * img.height - haut / 2, 0), img.height - haut)
    return img.crop([round(v) for v in (x, y, x + larg, y + haut)])


def charger(chemin, cadrages):
    """Photo recadrée pour chaque face, encodée pour le SVG. cadrages : {"recto": {"x": .., "y": ..}, "verso": {..}}."""
    img = ImageOps.exif_transpose(Image.open(chemin)).convert("RGB")
    vues = {}
    for face, fenetre in FENETRES.items():
        vue = recadrer(img, fenetre, cadrages[face]["x"], cadrages[face]["y"], cadrages[face].get("zoom", 1))
        dpi = vue.width * 25.4 / (fenetre[0] * CARTE / 700)
        if face == "recto" and dpi < 250:
            print(f"attention, {chemin.name} : {dpi:.0f} dpi une fois imprimée")
        tampon = io.BytesIO()
        vue.resize((1400, round(1400 * fenetre[1] / fenetre[0])), Image.LANCZOS).save(tampon, "JPEG", quality=92)
        vues[f"PHOTO_{face.upper()}"] = "data:image/jpeg;base64," + base64.b64encode(tampon.getvalue()).decode()
    return vues


def trouver_image(ligne, dossier):
    nom = (ligne.get(COLONNES["image"]) or "").strip()
    base = nom or slug(ligne[COLONNES["nom"]])
    if (dossier / base).is_file():
        return dossier / base
    for c in dossier.glob(f"{base}.*"):  # extension en minuscules ou majuscules (.JPG)
        if c.suffix.lower() in EXTENSIONS and c.is_file():
            return c


def coord(v, positif, negatif):
    return f"{abs(v):.2f}".replace(".", ",") + "° " + (positif if v >= 0 else negatif)


def champs(ligne, chemin, cadrages):
    v = {k: (ligne.get(c) or "").strip() for k, c in COLONNES.items()}
    lat, lon = (float(v[k].replace(",", ".")) for k in ("latitude", "longitude"))
    # « Montagne Sainte-Victoire (Pic des Mouches) » -> nom + sous-titre
    nom, sous_titre = re.fullmatch(r"(.*?)(?:\s*\((.*)\))?", v["nom"].replace("'", "’")).groups()
    x, y = position(lat, lon)
    gothic, demi = POLICES["League Gothic", "400"], POLICES["Barlow Semi Condensed", "600"]
    memes = v["massif"].casefold() == v["nom"].casefold()  # évite « Vignemale, Pyrénées » sous « Vignemale »
    info = justifier(v["info"].replace("'", "’"), POLICES["Barlow Semi Condensed", "500"],
                     CORPS_INFO, LARGEUR_INFO, LIGNES_INFO)
    massif = ", ".join(filter(None, ("" if memes else v["massif"], v["region"]))).replace("'", "’")
    return {
        **charger(chemin, cadrages),
        "CARTE": CARTE, "FOND": FOND, "ACCENT": ACCENT, "LIEU": LIEU,
        "NOM": nom, "SOUS_TITRE": sous_titre or "",
        "TAILLE_NOM_RECTO": f"{taille_ajustee(nom, gothic, 92):.1f}",
        "TAILLE_NOM_VERSO": f"{taille_ajustee(nom, gothic, 72):.1f}",
        "DECALAGE": "-42" if sous_titre else "0",  # le bandeau monte pour loger le sous-titre
        "ALTITUDE": f"{round(float(v['altitude'].replace(',', '.'))):,} m".replace(",", " "),
        "MASSIF": massif, "TAILLE_MASSIF": f"{taille_ajustee(massif, demi, 32, 405):.1f}",
        "LATITUDE": coord(lat, "N", "S"), "LONGITUDE": coord(lon, "E", "W"),
        **{f"INFO_{i}": t for i, (t, _) in enumerate(info, 1)}, "TAILLE_INFO": CORPS_INFO,
        **{f"ECART_{i}": f"{e:.2f}" for i, (_, e) in enumerate(info, 1)},
        "CARTE_X": f"{x:.1f}", "CARTE_Y": f"{y:.1f}",
    }


def planches(cartes):
    """Répartit les (recto, verso) en pages alternées recto, verso : [[(colonne, rangée, fichier)]].
    Les colonnes du verso sont inversées : la feuille retournée sur son bord long, chaque verso est derrière son recto."""
    n = NB_COLONNES * NB_RANGEES
    for debut in range(0, len(cartes), n):
        for face in (0, 1):
            yield [(NB_COLONNES - 1 - i % NB_COLONNES if face else i % NB_COLONNES, i // NB_COLONNES, c[face])
                   for i, c in enumerate(cartes[debut:debut + n])]


def imprimer(cartes, sortie):
    """PDF des planches A4. Les cartes, de même couleur au bord, se touchent : une seule coupe entre deux. La couleur
    déborde autour du bloc pour que la découpe ne laisse pas de blanc ; les traits de coupe sont dans les marges."""
    from playwright.sync_api import sync_playwright
    x0, y0 = (PAGE[0] - NB_COLONNES * CARTE) / 2, (PAGE[1] - NB_RANGEES * CARTE) / 2
    boite = '<div style="left:{:.3f}mm;top:{:.3f}mm;width:{}mm;height:{}mm;background:{}"></div>'.format
    recul = FOND_PERDU + 5  # traits de 5 mm, au bord de la couleur
    traits = "".join(boite(x0 + c * CARTE - .05, y, .1, 5, "#000")
                     for c in range(NB_COLONNES + 1) for y in (y0 - recul, PAGE[1] - y0 + recul - 5))
    traits += "".join(boite(x, y0 + r * CARTE - .05, 5, .1, "#000")
                      for r in range(NB_RANGEES + 1) for x in (x0 - recul, PAGE[0] - x0 + recul - 5))
    html = (f"<style>body {{ margin: 0 }} div, img {{ position: absolute }} img {{ width: {CARTE}mm }}"
            f"section {{ position: relative; overflow: hidden; width: {PAGE[0]}mm; height: {PAGE[1]}mm }}"
            "section + section { break-before: page }</style>")
    for faces in planches(cartes):
        html += "<section>" + traits
        coins = [(x0 + c * CARTE, y0 + r * CARTE, f) for c, r, f in faces]
        cote = CARTE + 2 * FOND_PERDU
        html += "".join(boite(x - FOND_PERDU, y - FOND_PERDU, cote, cote, FOND) for x, y, _ in coins)
        html += "".join(f'<img style="left:{x}mm;top:{y}mm" src="{f.resolve().as_uri()}">' for x, y, f in coins)
        html += "</section>"
    with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
        (Path(d) / "cartes.html").write_text(html, "utf-8")
        navigateur = p.chromium.launch()
        onglet = navigateur.new_page()
        onglet.goto((Path(d) / "cartes.html").as_uri(), timeout=0)
        onglet.pdf(path=sortie, width=f"{PAGE[0]}mm", height=f"{PAGE[1]}mm", print_background=True)
        navigateur.close()
    print(f"PDF : {sortie}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", type=Path, default=ICI / "sommets_france.csv")
    p.add_argument("--images", type=Path, default=ICI / "images")
    p.add_argument("--gabarits", type=Path, default=ICI / "gabarits")
    p.add_argument("--sortie", type=Path, default=ICI / "cartes")
    p.add_argument("--pdf", action="store_true", help="générer aussi le PDF à imprimer, cartes_a4.pdf (environ 1 min)")
    p.add_argument("--cadrages", type=Path, default=ICI / "cadrages.json",
                   help="centre de la photo par sommet et par face, en %%")
    p.add_argument("--texte", action="store_true", help="garder le texte éditable (polices à installer)")
    a = p.parse_args()

    gabarits = {f: (a.gabarits / f"{f}.svg").read_text("utf-8") for f in ("recto", "verso")}
    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        entete = f.readline()
        f.seek(0)
        lignes = list(csv.DictReader(f, delimiter=max(",;\t", key=entete.count)))
    cadrages = json.loads(a.cadrages.read_text("utf-8"))
    noms = {l[COLONNES["nom"]] for l in lignes}
    if inconnus := set(cadrages) - noms:
        raise SystemExit(f"{a.cadrages.name} : sommets absents du CSV : {', '.join(sorted(inconnus))}")
    if incomplets := sorted(n for n in noms if not all(
            isinstance(cadrages.get(n, {}).get(f, {}).get(k), (int, float)) for f in FENETRES for k in "xy")):
        raise SystemExit(f"{a.cadrages.name} : x et y à donner pour recto et verso de : {', '.join(incomplets)}")
    if zooms := sorted(n for n, c in cadrages.items() for f in c.values() if not f.get("zoom", 1) >= 1):
        raise SystemExit(f"{a.cadrages.name} : zoom inférieur à 1 pour : {', '.join(zooms)}")
    a.sortie.mkdir(parents=True, exist_ok=True)

    cartes, sans_image = [], []
    for ligne in lignes:
        nom = ligne[COLONNES["nom"]]
        chemin = trouver_image(ligne, a.images)
        if not chemin:
            sans_image.append(f"{nom} ({slug(nom)}.jpg)")
            continue
        valeurs = champs(ligne, chemin, cadrages[nom])
        difficile = (ligne.get(COLONNES["difficile"]) or "").strip().lower() in ("1", "true", "oui", "x")
        cartes.append([a.sortie / f"{slug(nom)}_{face}.svg" for face in gabarits])
        for fichier, svg in zip(cartes[-1], gabarits.values()):
            if not difficile:
                svg = re.sub(r"\s*<g id=\"difficile\".*?</g>", "", svg, flags=re.S)
            svg = re.sub(r"\{\{(\w+)\}\}", lambda m: escape(str(valeurs[m[1]])), svg)
            fichier.write_text(svg if a.texte else vectoriser(svg), "utf-8")
    print(f"{len(cartes)} sommets générés dans {a.sortie}")
    if sans_image:
        print(f"{len(sans_image)} sans image :\n  " + "\n  ".join(sans_image))
    if a.pdf:
        imprimer(cartes, ICI / "cartes_a4.pdf")


if __name__ == "__main__":
    main()
