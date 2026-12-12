"""Arcadia — coeur sans interface.

Les icones de la barre sont de vrais raccourcis Windows ranges dans
``raccourcis/<Categorie>/`` : la barre ne fait que les lire et les lancer.
Rien n'est supprime : retirer une icone la remet sur le bureau.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = "2.1.7"
URL_MAJ_DEFAUT = "https://api.github.com/repos/angelus57600-del/Arcadia/releases/latest"
_EXE_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
_DEV_DIR = Path(r"C:\Logiciels IA\Arcadia")
ICI = _EXE_DIR if (_EXE_DIR / "raccourcis").is_dir() else (_DEV_DIR if (_DEV_DIR / "raccourcis").is_dir() else _EXE_DIR)
RACCOURCIS = ICI / "raccourcis"
REGLAGES = ICI / "reglages.json"
CATEGORIES = ("Applications", "Applications IA", "Jeux")
EXTENSIONS = {".lnk", ".url", ".bat", ".cmd", ".vbs", ".exe", ".ps1"}

# Lanceurs et outils de jeu : avec les jeux, meme s'ils ne sont pas des liens Steam/Epic.
LANCEURS_JEU = {"1.start game.exe", "sacrifice", "steam", "epic games launcher", "romstation", "nexus emu hub",
                "eden - switch", "ouvrir eden (secours)", "retroarch - reglage manette", "wand (wemod)"}
# Logiciels et outils IA : ranges dans « Applications IA ».
APPLICATIONS_IA = {
    "antigravity", "antigravity ide", "assetsort", "aurorastudio", "celestis forge", "cleantidy",
    "comfy desktop", "cursor", "deepl", "folia", "forge royale", "kodia", "la plume",
    "mediahub", "mfg super motion", "murmur", "murmure", "neatpc", "octarose", "ordalis", "paisa",
    "lancer_paisa.bat", "pinokio", "smart exe builder", "void", "zcode", "rewinback",
    "angelus nova live", "sprite force royal",
}
# Outils de creation installes via Steam : avec les applications.
OUTILS_STEAM = {"rpg maker mv", "rpg maker vx ace", "rpg maker xp", "smile game builder", "rpg in a box demo",
                "scrap mechanic mod tool", "assetto corsa dedicated server"}


@dataclass
class Reglages:
    bord: str = "haut"            # haut | bas | gauche | droite
    taille: int = 40              # cote des icones (px)
    masquage: bool = True         # retractable : cachee, sort apres `delai` s de souris immobile au bord
    delai: float = 2.5            # secondes d'immobilite avant apparition
    longueur: int = 0             # % du bord de l'ecran (0 = auto, selon le nombre d'icones)
    epaisseur: int = 0            # px ajoutes a l'epaisseur automatique (0 = auto)
    delai_sortie: float = 1.5     # secondes hors de la barre (marge 40 px) avant qu'elle rentre
    categorie: str = "Applications"
    # Style (menu « Style… ») : tout est reglable, apercu en direct.
    opacite: int = 88             # % d'opacite du fond
    arrondi: int = 16             # rayon des angles (0 = carres)
    fond: str = "#151b23"
    accent: str = "#2ee6c8"
    bordure: str = "#2a3644"
    effet_survol: str = "zoom_halo"   # aucun | zoom | halo | zoom_halo
    ombre: bool = True
    verre: bool = True            # degrade clair en haut, effet verre
    bordure_lumineuse: bool = False
    affichage_en_ligne: bool = False  # False = onglets cliquables (sobre)
    afficher_noms: bool = True        # affiche le nom court sous chaque icone
    ecran: str = ""                   # nom de l'ecran cible ("" = principal)
    raccourci_clavier: bool = True    # Alt+Espace pour ouvrir/fermer
    url_maj: str = URL_MAJ_DEFAUT

    @classmethod
    def lire(cls) -> "Reglages":
        try:
            data = json.loads(REGLAGES.read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        except (OSError, ValueError, TypeError):
            return cls()

    def ecrire(self) -> None:
        REGLAGES.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")


def dossier(categorie: str) -> Path:
    d = RACCOURCIS / categorie
    d.mkdir(parents=True, exist_ok=True)
    return d


def categories() -> list[str]:
    """Categories connues : Applications, Jeux, puis les autres dossiers valides."""
    for base in CATEGORIES:
        dossier(base)
    autres = sorted(
        d.name for d in RACCOURCIS.iterdir()
        if d.is_dir() and d.name not in CATEGORIES and not d.name.startswith(("_", "."))
    )
    return [*CATEGORIES, *autres]


def creer_categorie(nom_cat: str) -> Path:
    propre = "".join(c for c in nom_cat.strip() if c not in r'\/:*?"<>|')
    if not propre:
        raise ValueError("Nom de catégorie invalide.")
    return dossier(propre)


ORDRE = ICI / "ordre.json"


def lire_ordre() -> dict[str, list[str]]:
    try:
        data = json.loads(ORDRE.read_text(encoding="utf-8"))
        return {k: [str(x) for x in v] for k, v in data.items() if isinstance(v, list)}
    except (OSError, ValueError, AttributeError):
        return {}


def ecrire_ordre(categorie: str, noms: list[str]) -> None:
    """Ordre choisi par glisser-deposer, garde d'un onglet a l'autre et d'un lancement a l'autre."""
    ordre = lire_ordre()
    ordre[categorie] = noms
    ORDRE.write_text(json.dumps(ordre, indent=2, ensure_ascii=False), encoding="utf-8")


def elements(categorie: str) -> list[Path]:
    """Icones dans l'ordre memorise ; les nouvelles a la fin (ordre alphabetique)."""
    fichiers = sorted((f for f in dossier(categorie).iterdir() if f.suffix.lower() in EXTENSIONS),
                      key=lambda f: f.stem.lower())
    rang = {nom: i for i, nom in enumerate(lire_ordre().get(categorie, []))}
    return sorted(fichiers, key=lambda f: rang.get(f.name, len(rang)))


def nom(chemin: Path) -> str:
    return chemin.stem if chemin.suffix.lower() in (".lnk", ".url") else chemin.name


def classer(chemin: Path) -> str:
    """Jeux : Steam/Epic et lanceurs ; Applications IA : logiciels IA ; reste : Applications."""
    n = nom(chemin).lower()
    if n in LANCEURS_JEU or chemin.stem.lower() in LANCEURS_JEU:
        return "Jeux"
    if n in APPLICATIONS_IA or chemin.stem.lower() in APPLICATIONS_IA:
        return "Applications IA"
    if n in OUTILS_STEAM or n.startswith("rpgツクール"):
        return "Applications"
    if chemin.suffix.lower() == ".url":
        try:
            texte = chemin.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            texte = ""
        if "steam://rungameid/" in texte or "com.epicgames.launcher://" in texte:
            return "Jeux"
    return "Applications"


def _libre(cible: Path) -> Path:
    """Ne remplace jamais un fichier existant : « nom (2).lnk »..."""
    n = 2
    base = cible
    while cible.exists():
        cible = base.with_name(f"{base.stem} ({n}){base.suffix}")
        n += 1
    return cible


def ajouter(source: Path, categorie: str | None = None, deplacer: bool = True) -> Path:
    """Range un raccourci/fichier dans la barre. Un .exe recoit un raccourci (.lnk), l'exe ne bouge pas."""
    source = Path(source)
    categorie = categorie or classer(source)
    if source.suffix.lower() == ".exe":
        cible = _libre(dossier(categorie) / f"{source.stem}.lnk")
        creer_raccourci(source, cible)
        return cible
    cible = _libre(dossier(categorie) / source.name)
    if deplacer:
        shutil.move(str(source), cible)
    else:
        shutil.copy2(source, cible)
    return cible


def changer_categorie(chemin: Path, categorie: str) -> Path:
    cible = _libre(dossier(categorie) / chemin.name)
    shutil.move(str(chemin), cible)
    return cible


def programmes_menu_demarrer() -> list[Path]:
    """Liste les raccourcis d'applications presents dans le Menu Demarrer Windows."""
    racines = [
        Path(os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")),
        Path(os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs")),
    ]
    vus: dict[str, Path] = {}
    for r in racines:
        if not r.is_dir():
            continue
        for f in r.rglob("*"):
            if not f.is_file() or f.suffix.lower() not in (".lnk", ".url"):
                continue
            low = f.stem.lower()
            if any(mot in low for mot in ("uninstall", "désinstaller", "desinstaller", "readme", "aide", "help")):
                continue
            vus.setdefault(low, f)
    return sorted(vus.values(), key=lambda p: p.stem.lower())


def bureau() -> Path:
    return Path(os.path.expandvars(r"%USERPROFILE%\Desktop"))


def remettre_sur_bureau(chemin: Path) -> Path:
    cible = _libre(bureau() / chemin.name)
    shutil.move(str(chemin), cible)
    return cible


def mettre_a_la_corbeille(chemin: Path) -> None:
    """Envoie un fichier/raccourci dans la Corbeille Windows (recuperable)."""
    import ctypes.wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.wintypes.HWND),
            ("wFunc", ctypes.c_uint),
            ("pFrom", ctypes.c_wchar_p),
            ("pTo", ctypes.c_wchar_p),
            ("fFlags", ctypes.c_uint16),
            ("fAnyOperationsAborted", ctypes.wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = str(chemin) + "\0\0"
    op.fFlags = 0x0040 | 0x0010 | 0x0004  # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if res != 0 or op.fAnyOperationsAborted:
        raise OSError(f"Impossible d'envoyer à la corbeille (code {res}).")


def _cle_doublon(chemin: Path) -> str:
    n = chemin.stem.lower().strip()
    for suf in (" - copie", " (2)", " (3)", " (4)"):
        if n.endswith(suf):
            n = n[: -len(suf)].strip()
    if n == "murmure":
        n = "murmur"
    return n


def nettoyer_et_reclasser() -> str:
    """Deplace les doublons vers _doublons/ sans ecraser vos classements manuels."""
    doublons_dir = RACCOURCIS / "_doublons"
    doublons_dir.mkdir(parents=True, exist_ok=True)
    doublons = 0

    vus: dict[str, Path] = {}
    for cat in categories():
        for f in sorted(dossier(cat).iterdir(), key=lambda p: p.name.lower()):
            if not f.is_file() or f.suffix.lower() not in EXTENSIONS:
                continue
            stem_low = f.stem.lower()
            if stem_low.endswith((" - copie", " (2)", " (3)")) or f.name.lower() in (
                "installer_rpgmaker_tools.bat", "ouvrir eden (secours).vbs"
            ):
                shutil.move(str(f), _libre(doublons_dir / f.name))
                doublons += 1
                continue
            cle = _cle_doublon(f)
            if cle in vus:
                shutil.move(str(f), _libre(doublons_dir / f.name))
                doublons += 1
            else:
                vus[cle] = f
    return f"{doublons} doublon(s) retiré(s)."


def lancer(chemin: Path) -> None:
    os.startfile(str(chemin))  # comme un double-clic


def lancer_admin(chemin: Path) -> None:
    """Lance un raccourci ou programme avec elevation UAC."""
    ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", str(chemin), None, str(chemin.parent), 1)
    if ret <= 32:
        raise OSError(f"Échec du lancement administrateur (code {ret}).")


def renommer(chemin: Path, nouveau_nom: str) -> Path:
    propre = "".join(c for c in nouveau_nom.strip() if c not in r'\/:*?"<>|')
    if not propre:
        raise ValueError("Nom invalide.")
    cible = _libre(chemin.with_name(f"{propre}{chemin.suffix}"))
    chemin.rename(cible)
    return cible


def trouver_firefox() -> Path | None:
    """Localise firefox.exe sous Windows (chemins standards puis registre)."""
    candidats = [
        Path(os.path.expandvars(r"%ProgramFiles%\Mozilla Firefox\firefox.exe")),
        Path(os.path.expandvars(r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe")),
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Mozilla Firefox\firefox.exe")),
    ]
    for p in candidats:
        if p.is_file():
            return p
    try:
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\firefox.exe") as k:
                    val, _ = winreg.QueryValueEx(k, "")
                    if val and Path(val).is_file():
                        return Path(val)
            except OSError:
                pass
    except ImportError:
        pass
    return None


def rechercher_google_firefox(requete: str) -> bool:
    """Ouvre une recherche Google dans un nouvel onglet Firefox (repli navigateur par defaut)."""
    q = requete.strip()
    if not q:
        return False
    url = f"https://www.google.com/search?q={urllib.parse.quote_plus(q)}"
    ff = trouver_firefox()
    if ff is not None:
        subprocess.Popen([str(ff), "-new-tab", url],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    webbrowser.open(url)
    return False


def _tuple_version(v: str) -> tuple[int, ...]:
    nums = []
    for part in v.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            nums.append(int(digits))
    return tuple(nums) or (0,)


def verifier_mise_a_jour(url: str = "") -> tuple[bool, str, str, bool]:
    """Verifie GitHub Releases/JSON. Retourne (dispo, version, url_dl, est_installateur)."""
    source = url.strip() or URL_MAJ_DEFAUT
    if source.startswith("https://github.com/"):
        parts = [p for p in source[len("https://github.com/"):].split("/") if p]
        if len(parts) >= 2:
            source = f"https://api.github.com/repos/{parts[0]}/{parts[1]}/releases/latest"
    req = urllib.request.Request(source, headers={"User-Agent": f"Arcadia/{VERSION}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    dist = str(data.get("version") or data.get("tag_name") or "").strip()
    lien = str(data.get("url") or data.get("html_url") or source).strip()
    est_inst = False
    assets = data.get("assets")
    if isinstance(assets, list):
        setup_url = ""
        exe_url = ""
        for a in assets:
            if not isinstance(a, dict):
                continue
            nom_a = str(a.get("name") or "").lower()
            dl = str(a.get("browser_download_url") or "")
            if not dl:
                continue
            if "setup" in nom_a and nom_a.endswith(".exe"):
                setup_url = dl
            elif nom_a == "arcadia.exe":
                exe_url = dl
        if setup_url:
            lien = setup_url
            est_inst = True
        elif exe_url:
            lien = exe_url
    if not dist:
        return False, VERSION, lien, est_inst
    return _tuple_version(dist) > _tuple_version(VERSION), dist, lien, est_inst


def telecharger_et_lancer_maj(url_dl: str, est_installateur: bool) -> None:
    """Telecharge l'installateur ou l'exe dans %TEMP% et lance la mise a jour apres fermeture."""
    import tempfile
    if not url_dl.lower().endswith(".exe"):
        webbrowser.open(url_dl)
        return
    cible = Path(tempfile.gettempdir()) / ("Arcadia_Setup_Update.exe" if est_installateur else "Arcadia_Update.exe")
    req = urllib.request.Request(url_dl, headers={"User-Agent": f"Arcadia/{VERSION}"})
    with urllib.request.urlopen(req, timeout=60) as resp, cible.open("wb") as out:
        shutil.copyfileobj(resp, out)
    bat = Path(tempfile.gettempdir()) / "arcadia_maj.bat"
    if est_installateur:
        # Laisse Arcadia se fermer proprement avant de lancer l'installateur via un .bat sans guillemets imbriques.
        contenu = f'@echo off\r\ntimeout /t 2 /nobreak >nul\r\n"{cible}" /SILENT /NORESTART\r\n'
    else:
        exe_actuel = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else (ICI / "Arcadia.exe")
        contenu = (
            f'@echo off\r\ntimeout /t 2 /nobreak >nul\r\n'
            f'move /y "{cible}" "{exe_actuel}" >nul\r\n'
            f'start "" "{exe_actuel}" --ouvrir\r\n'
        )
    bat.write_text(contenu, encoding="utf-8")
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def exporter_config(destination: Path) -> None:
    """Sauvegarde reglages.json et ordre.json dans une archive zip."""
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in (REGLAGES, ORDRE):
            if f.is_file():
                zf.write(f, arcname=f.name)


def importer_config(source: Path) -> None:
    """Restaure reglages.json et ordre.json depuis une archive zip."""
    with zipfile.ZipFile(source, "r") as zf:
        for name in ("reglages.json", "ordre.json"):
            if name in zf.namelist():
                (ICI / name).write_bytes(zf.read(name))


def ouvrir_emplacement(chemin: Path) -> None:
    subprocess.Popen(["explorer", "/select,", str(chemin)])


_INDEX_LNK: dict[str, tuple[str, str]] = {}


def indexer_raccourcis() -> dict[str, tuple[str, str]]:
    """Lit TargetPath et IconLocation de tous les .lnk en un seul appel."""
    script = (
        '$sh=New-Object -ComObject WScript.Shell;'
        f'Get-ChildItem -Path "{RACCOURCIS}" -Recurse -Filter *.lnk | ForEach-Object {{'
        '$s=$sh.CreateShortcut($_.FullName);'
        'Write-Output ($_.FullName+"`t"+$s.TargetPath+"`t"+$s.IconLocation)'
        '}'
    )
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    index: dict[str, tuple[str, str]] = {}
    for ligne in res.stdout.splitlines():
        parts = ligne.split("\t")
        if len(parts) >= 3:
            ic = parts[2].split(",")[0].strip()
            index[parts[0].lower()] = (parts[1].strip(), ic)
    _INDEX_LNK.clear()
    _INDEX_LNK.update(index)
    return _INDEX_LNK


def infos_raccourci(chemin: Path) -> tuple[str, str]:
    if not _INDEX_LNK:
        indexer_raccourcis()
    return _INDEX_LNK.get(str(chemin).lower(), ("", ""))


# ------------------------------------------------------------ icones inactives / reparation
def cibles_lnk(fichiers: list[Path]) -> dict[str, str]:
    """Cible (TargetPath) de chaque .lnk, en un seul appel PowerShell. Cle : chemin en minuscules."""
    import tempfile
    lnks = [str(f) for f in fichiers if f.suffix.lower() == ".lnk"]
    if not lnks:
        return {}
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8-sig") as t:
        t.write("\n".join(lnks))
        liste = t.name
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "$sh=New-Object -ComObject WScript.Shell;"
        f"Get-Content -LiteralPath '{liste}' -Encoding UTF8 | ForEach-Object {{"
        "try { $s=$sh.CreateShortcut($_); Write-Output ($_+[char]9+$s.TargetPath) } catch {} }"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        sortie = res.stdout
    except (OSError, subprocess.SubprocessError):
        sortie = ""
    finally:
        try:
            os.unlink(liste)
        except OSError:
            pass
    cibles: dict[str, str] = {}
    for ligne in sortie.splitlines():
        if "\t" in ligne:
            lien, cible = ligne.split("\t", 1)
            cibles[lien.strip().lower()] = cible.strip()
    return cibles


def jeux_steam_installes() -> set[str] | None:
    """Numeros des jeux Steam installes (appmanifest_*.acf), ou None si Steam est introuvable."""
    import re
    racines: list[Path] = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            racines.append(Path(winreg.QueryValueEx(k, "SteamPath")[0]))
    except OSError:
        pass
    racines += [Path(os.path.expandvars(r"%ProgramFiles(x86)%\Steam")), Path(os.path.expandvars(r"%ProgramFiles%\Steam"))]
    steam = next((r for r in racines if (r / "steamapps").is_dir()), None)
    if steam is None:
        return None
    bibliotheques = {steam / "steamapps"}
    try:
        vdf = (steam / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf):
            bibliotheques.add(Path(m.group(1).replace("\\\\", "\\")) / "steamapps")
    except OSError:
        pass
    ids: set[str] = set()
    for b in bibliotheques:
        try:
            ids.update(f.stem.split("_", 1)[1] for f in b.glob("appmanifest_*.acf"))
        except OSError:
            pass
    return ids


def _chemin_disparu(cible: str) -> bool:
    """Vrai seulement si on est sur que la cible a disparu (un disque debranche ne compte pas)."""
    if not cible or "://" in cible or cible.lower().startswith("shell:"):
        return False
    p = Path(os.path.expandvars(cible))
    if not p.is_absolute():
        return False
    if p.anchor and not Path(p.anchor).exists():
        return False  # disque externe absent : l'icone n'est pas cassee pour autant
    return not p.exists()


def est_inactif(chemin: Path, cibles: dict[str, str], steam: set[str] | None) -> bool:
    """Icone dont le logiciel ou le jeu n'existe plus."""
    import re
    ext = chemin.suffix.lower()
    if not chemin.exists():
        return True
    if ext == ".lnk":
        return _chemin_disparu(cibles.get(str(chemin).lower(), ""))
    if ext == ".url":
        try:
            texte = chemin.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False
        m = re.search(r"^URL=(.+)$", texte, re.MULTILINE | re.IGNORECASE)
        url = m.group(1).strip() if m else ""
        jeu = re.match(r"steam://rungameid/(\d+)", url, re.IGNORECASE)
        if jeu and steam is not None and int(jeu.group(1)) <= 0xFFFFFFFF:
            return jeu.group(1) not in steam  # les jeux « non Steam » ont des numeros geants : ignores
        if url.lower().startswith("file:///"):
            return _chemin_disparu(urllib.parse.unquote(url[8:]).replace("/", "\\"))
    return False


def elements_barre() -> list[Path]:
    return [f for cat in categories() for f in elements(cat)]


def remplacer_icone(ancienne: Path, nouvelle_source: Path) -> Path:
    """Remplace une icone cassee par une copie d'un raccourci valide, en gardant sa place dans la barre."""
    cible = ancienne.with_name(ancienne.stem + nouvelle_source.suffix)
    shutil.copy2(nouvelle_source, cible)
    if cible != ancienne and ancienne.exists():
        ancienne.unlink()
        ordre = lire_ordre().get(ancienne.parent.name)
        if ordre and ancienne.name in ordre:
            ordre[ordre.index(ancienne.name)] = cible.name
            ecrire_ordre(ancienne.parent.name, ordre)
    _INDEX_LNK.clear()
    return cible


def verifier_et_reparer() -> tuple[list[Path], list[str]]:
    """Repare les icones cassees avec le Menu Demarrer quand c'est possible.
    Retourne (icones toujours inactives, noms des icones reparees)."""
    barre = elements_barre()
    menu = programmes_menu_demarrer()
    cibles = cibles_lnk(barre + menu)
    steam = jeux_steam_installes()
    valides: dict[str, Path] = {}
    for m in menu:
        if not est_inactif(m, cibles, steam):
            valides.setdefault(_cle_doublon(m), m)
    inactifs: list[Path] = []
    repares: list[str] = []
    for f in barre:
        if not est_inactif(f, cibles, steam):
            continue
        source = valides.get(_cle_doublon(f))
        if source is not None:
            try:
                remplacer_icone(f, source)
                repares.append(nom(f))
                continue
            except OSError:
                pass
        inactifs.append(f)
    return inactifs, repares


def creer_raccourci(cible: Path, lien: Path) -> None:
    """Raccourci Windows (.lnk) via WScript.Shell, sans dependance Python."""
    script = (f'$s=(New-Object -ComObject WScript.Shell).CreateShortcut("{lien}");'
              f'$s.TargetPath="{cible}";$s.WorkingDirectory="{Path(cible).parent}";$s.Save()')
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def demarrage_windows() -> Path:
    return Path(os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup")) / "Arcadia.lnk"


def lancer_avec_windows(actif: bool) -> None:
    lien = demarrage_windows()
    if actif:
        cible = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else (ICI / "Arcadia.bat")
        creer_raccourci(cible, lien)
    elif lien.exists():
        lien.unlink()
