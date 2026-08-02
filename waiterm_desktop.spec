# Génère un exécutable autonome de l'app desktop (pas besoin de Python installé
# côté utilisateur final).
#
# Usage :
#   pip install pyinstaller
#   pyinstaller waiterm_desktop.spec
#   -> dist/waiterm-desktop/ (dossier) ou dist/waiterm-desktop (binaire selon OS)
#
# Remarques :
#   - Les modèles GGUF ne sont PAS embarqués (ils se téléchargent au premier
#     lancement dans ./models, à côté de l'exécutable). Prévoir un accès réseau.
#   - Sur macOS, pour un vrai .app avec icône dans le Dock, ajouter `--windowed`
#     et un fichier .icns via `--icon=`.
#   - sentence-transformers / llama-cpp-python embarquent des poids/binaires :
#     le build peut prendre plusieurs minutes et peser plusieurs centaines de Mo.

# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ["src/waiterm/desktop.py"],
    pathex=["src"],
    hiddenimports=[
        "waiterm.webui.bridge",
    ],
    datas=[
        ("src/waiterm/webui/index.html", "waiterm/webui"),
        ("src/waiterm/webui/style.css", "waiterm/webui"),
        ("src/waiterm/webui/app.js", "waiterm/webui"),
    ],
    hookspath=[],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="waiterm-desktop",
    console=False,   # pas de fenêtre console derrière la fenêtre webview
    onefile=False,
)
