"""Range les icones du bureau dans la barre (deplacees, jamais supprimees).

Bureau de l'utilisateur : deplace. Bureau public (C:\\Users\\Public\\Desktop) :
copie dans la barre puis retire du bureau si Windows l'autorise (sinon il faut
les droits administrateur : l'icone reste, signale dans le bilan).
Les dossiers restent sur le bureau. Un journal permet de tout remettre.
"""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

from barre import core

JOURNAL = core.ICI / "journal_rangement.tsv"


def bureau_public() -> Path:
    return Path(os.path.expandvars(r"%PUBLIC%\Desktop"))


def ranger_bureau() -> str:
    ranges, restes = [], []
    lignes = []
    for source_dir, public in ((core.bureau(), False), (bureau_public(), True)):
        if not source_dir.is_dir():
            continue
        for f in sorted(source_dir.iterdir()):
            if not f.is_file() or f.suffix.lower() not in core.EXTENSIONS or f.name.lower() == "desktop.ini":
                continue
            categorie = core.classer(f)
            if public:
                cible = core.ajouter(f, categorie, deplacer=False)
                try:
                    f.unlink()
                except OSError:
                    restes.append(f.name)
            else:
                cible = core.ajouter(f, categorie)
            ranges.append(f"{categorie} : {core.nom(f)}")
            lignes.append(f"{f}\t{cible}")
    if lignes:
        with JOURNAL.open("a", encoding="utf-8") as j:
            j.write(f"# {datetime.now():%Y-%m-%d %H:%M}\n" + "\n".join(lignes) + "\n")
    jeux = sum(1 for r in ranges if r.startswith("Jeux"))
    bilan = f"{len(ranges)} icônes rangées : {jeux} jeux, {len(ranges) - jeux} applications."
    if restes:
        bilan += (f"\n\n{len(restes)} icônes du bureau public sont copiées dans la barre mais Windows "
                  "refuse de les retirer du bureau sans droits administrateur :\n" + ", ".join(restes))
    return bilan


def tout_remettre() -> int:
    """Remet chaque icone a son emplacement d'origine (d'apres le journal)."""
    n = 0
    if not JOURNAL.is_file():
        return 0
    for ligne in JOURNAL.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("#") or "\t" not in ligne:
            continue
        origine, cible = (Path(x) for x in ligne.split("\t"))
        if cible.exists() and not origine.exists():
            try:
                shutil.move(str(cible), origine)
                n += 1
            except OSError:
                pass
    return n


if __name__ == "__main__":
    import sys
    print(tout_remettre() if "--remettre" in sys.argv else ranger_bureau())
