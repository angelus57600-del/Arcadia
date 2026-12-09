# Arcadia (v2.1.6)

Barre de lancement flottante et rétractable pour Windows.

## Fonctionnalités
- **Catégories dédiées** : `Applications`, `Applications IA` et `Jeux` (onglets ou affichage en ligne).
- **Noms et icônes** : résolution automatique des icônes de raccourcis `.lnk` / `.url` avec pastille monogramme si la cible est absente, et affichage du nom court sous chaque icône.
- **Navigation fluide** : défilement à la molette de la souris sur les icônes et la barre.
- **Recherche locale & Google (Firefox)** : filtrage instantané des raccourcis + lancement direct d'une recherche Google dans un nouvel onglet Firefox (`G` ou `Ctrl+Entrée`).
- **Fenêtre flottante des paramètres** : ouverte au centre de l'écran via la roue dentée (`⚙`), déplaçable à la souris, avec mémorisation de position et sous-fenêtres centrées.
- **Mises à jour** : vérification automatique via GitHub Releases (`angelus57600-del/Arcadia`).

## Compilation et Installateur
1. **Compiler l'exécutable autonome** (`Arcadia.exe`) :
   ```powershell
   py -3.12 -m PyInstaller --noconfirm --clean --noconsole --onefile --icon barre.ico --name Arcadia barre\__main__.py
   ```
2. **Compiler l'installateur** (`Arcadia_Setup_2.1.6.exe` via Inno Setup) :
   ```powershell
   & "C:\Logiciels IA\Smart EXE Builder\programme\_moteur\inno\ISCC.exe" arcadia.iss
   ```
   L'installateur laisse toujours **choisir le dossier d'installation** (`DisableDirPage=no`) et met à jour les raccourcis (Bureau, Menu Démarrer, Démarrage Windows).
