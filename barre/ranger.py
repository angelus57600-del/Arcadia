"""Range les icones du bureau dans la barre (deplacees, jamais supprimees).

Bureau de l'utilisateur : deplace. Bureau public (C:\\Users\\Public\\Desktop) :
copie dans la barre puis retire du bureau si Windows l'autorise (sinon il faut
les droits administrateur : l'icone reste, signale dans le bilan).
Les dossiers restent sur le bureau. Un journal permet de tout remettre.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from barre import core

JOURNAL = core.ICI / "journal_rangement.tsv"


def bureau_public() -> Path:
    return Path(os.path.expandvars(r"%PUBLIC%\Desktop"))


RACCOURCIS_GARDES = {"arcadia"}  # le raccourci qui ouvre la barre reste sur le bureau


@dataclass
class Bilan:
    ranges: list[str] = field(default_factory=list)      # « Categorie : nom » ajoutes a la barre
    doublons: int = 0                                    # deja dans la barre : retires du bureau
    repares: list[str] = field(default_factory=list)     # icone cassee de la barre remplacee
    restes: list[str] = field(default_factory=list)      # bureau public : Windows refuse de les retirer

    @property
    def total(self) -> int:
        return len(self.ranges) + self.doublons

    def texte(self) -> str:
        jeux = sum(1 for r in self.ranges if r.startswith("Jeux"))
        t = f"{len(self.ranges)} icône(s) rangée(s) : {jeux} jeu(x), {len(self.ranges) - jeux} application(s)."
        if self.doublons:
            t += f" {self.doublons} déjà dans la barre, retirée(s) du bureau (Corbeille)."
        if self.repares:
            t += f" Réparée(s) : {', '.join(self.repares)}."
        if self.restes:
            t += f" {len(self.restes)} icône(s) du bureau public restent : Windows demande les droits administrateur."
        return t


def _a_ranger(f: Path) -> bool:
    return (f.is_file() and f.suffix.lower() in core.EXTENSIONS and f.name.lower() != "desktop.ini"
            and core.nom(f).lower() not in RACCOURCIS_GARDES)


def _retirer_du_bureau(f: Path, public: bool, bilan: Bilan) -> bool:
    try:
        if public:
            f.unlink()
        else:
            core.mettre_a_la_corbeille(f)  # recuperable
        return True
    except OSError:
        bilan.restes.append(f.name)
        return False


def ranger() -> Bilan:
    """Vide le bureau dans la barre : nouveautes ajoutees, doublons retires, icones cassees reparees.
    Un .exe ou un script n'est jamais supprime du bureau : seuls les raccourcis (.lnk, .url) le sont."""
    bilan = Bilan()
    sources = [(f, public) for d, public in ((core.bureau(), False), (bureau_public(), True)) if d.is_dir()
               for f in sorted(d.iterdir()) if _a_ranger(f)]
    if not sources:
        return bilan
    barre: dict[str, Path] = {}
    for f in core.elements_barre():
        barre.setdefault(core._cle_doublon(f), f)
    cibles = core.cibles_lnk([f for f, _ in sources] + list(barre.values()))
    steam = core.jeux_steam_installes()
    lignes = []
    for f, public in sources:
        raccourci = f.suffix.lower() in (".lnk", ".url")
        existant = barre.get(core._cle_doublon(f))
        if existant is not None:
            if not raccourci:
                continue  # un vrai programme ou script reste ou il est
            if core.est_inactif(existant, cibles, steam) and not core.est_inactif(f, cibles, steam):
                try:
                    barre[core._cle_doublon(f)] = core.remplacer_icone(existant, f)
                    bilan.repares.append(core.nom(existant))
                except OSError:
                    continue
                _retirer_du_bureau(f, public, bilan)
            elif _retirer_du_bureau(f, public, bilan):
                bilan.doublons += 1
            continue
        categorie = core.classer(f)
        try:
            if public:
                cible = core.ajouter(f, categorie, deplacer=False)
                _retirer_du_bureau(f, True, bilan)
            else:
                cible = core.ajouter(f, categorie)
        except OSError:
            continue
        barre[core._cle_doublon(f)] = cible
        bilan.ranges.append(f"{categorie} : {core.nom(f)}")
        lignes.append(f"{f}\t{cible}")
    if lignes:
        with JOURNAL.open("a", encoding="utf-8") as j:
            j.write(f"# {datetime.now():%Y-%m-%d %H:%M}\n" + "\n".join(lignes) + "\n")
    return bilan


def ranger_bureau() -> str:
    return ranger().texte()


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
