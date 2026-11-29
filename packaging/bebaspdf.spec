# -*- mode: python ; coding: utf-8 -*-
# Spec PyInstaller untuk BebasPDF. Jalankan dari folder proyek:
#     pyinstaller packaging/bebaspdf.spec --noconfirm
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent
ICON = ROOT / "bebaspdf" / "resources" / ("icon.ico" if sys.platform == "win32" else "icon.icns")

datas = [(str(ROOT / "bebaspdf" / "resources"), "bebaspdf/resources")]
datas += collect_data_files("pptx")   # template bawaan python-pptx
datas += collect_data_files("docx")   # template bawaan python-docx (dipakai pdf2docx)

# Modul Qt yang tidak dipakai dibuang agar installer lebih kecil.
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtBluetooth", "PySide6.QtSql",
    "tkinter", "matplotlib", "IPython", "pytest",
    "pandas", "scipy", "pymupdf4llm", "pymupdf.layout",
]
# Pustaka Qt/PyMuPDF besar yang tidak dipakai, disaring dari hasil analisis.
DROP = ("Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6WebEngine", "Qt6VirtualKeyboard", "Qt6Designer",
        "pymupdf/layout", "pymupdf\\layout", "mupdf-devel")

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=["pdf2docx", "openpyxl", "pptx", "docx", "PySide6.QtPrintSupport"],
    excludes=EXCLUDES,
    noarchive=False,
    # python-pptx membaca template lewat path relatif "oxml/../templates",
    # jadi file .py-nya harus ikut tersalin sebagai file biasa.
    module_collection_mode={"pptx": "pyz+py"},
)
a.binaries = [b for b in a.binaries if not any(d in b[0] or d in b[1] for d in DROP)]
a.datas = [d for d in a.datas if not any(x in d[0] or x in d[1] for x in DROP)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="BebasPDF",
    console=False,
    icon=str(ICON),
)
coll = COLLECT(exe, a.binaries, a.datas, name="BebasPDF")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="BebasPDF.app",
        icon=str(ICON),
        bundle_identifier="id.bebaspdf.app",
        info_plist={
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "PDF Document",
                "CFBundleTypeRole": "Editor",
                "LSItemContentTypes": ["com.adobe.pdf"],
            }],
        },
    )
