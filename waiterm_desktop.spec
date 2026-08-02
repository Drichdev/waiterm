# Usage :
#   pip install pyinstaller
#   pyinstaller waiterm_desktop.spec
#
# Résultat :
#   - macOS : dist/Waiterm.app 
#   - Windows/Linux : dist/Waiterm/Waiterm(.exe)
#
# Icône :
#   - macOS  : fichier .icns (voir plus bas pour convertir un .png/.ico)
#   - Windows: fichier .ico
#   Place le fichier dans ./assets/ et ajuste ICON_PATH ci-dessous.

# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

APP_NAME = "Waiterm"
ICON_PATH = "assets/logo.icns" if sys.platform == "darwin" else "assets/logo.ico"
ICON_PATH = ICON_PATH if Path(ICON_PATH).exists() else None  # build sans icône si absente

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
        ("src/waiterm/webui/fonts", "waiterm/webui/fonts"),
    ],
    hookspath=[],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    console=False,  # pas de fenêtre console derrière la fenêtre webview
    icon=ICON_PATH,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name=APP_NAME,
)


app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon=ICON_PATH,
    bundle_identifier="com.drichdev.waiterm",
    info_plist={
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": "0.1.0",
        "NSHighResolutionCapable": True,
    },
)
