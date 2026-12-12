import os
import sys

if getattr(sys, "frozen", False):
    # Les programmes lances par Arcadia (mise a jour, installateur, autres exe PyInstaller)
    # ne doivent pas heriter de son environnement PyInstaller : sinon ils cherchent
    # python312.dll dans le dossier _MEI temporaire d'Arcadia, supprime a sa fermeture.
    for _var in [v for v in os.environ if v.startswith("_PYI_") or v in ("_MEIPASS2",)]:
        os.environ.pop(_var, None)
    os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

from barre.app import principal

raise SystemExit(principal())
