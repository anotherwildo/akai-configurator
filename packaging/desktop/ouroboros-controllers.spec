# PyInstaller spec for macOS (Ouroboros Controllers.app) and Windows (Ouroboros Controllers\Ouroboros Controllers.exe).
# Built by .github/workflows/desktop.yml:  pyinstaller packaging/desktop/ouroboros-controllers.spec
import os
import re
import sys

root = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
version = re.search(r'^version = "([^"]+)"', open(os.path.join(root, "pyproject.toml"),
                                                  encoding="utf-8").read(), re.M).group(1)
mac = sys.platform == "darwin"
icon = os.path.join(root, "build", "ouroboros-controllers.icns" if mac else "ouroboros-controllers.ico")

a = Analysis(
    [os.path.join(SPECPATH, "ouroboros-controllers-app.py")],
    pathex=[root],
    datas=[(os.path.join(root, src), dest) for src, dest in (
        ("data/ouroboros-controllers.svg", "ouroboros_controllers/icons"),
        ("ouroboros_controllers/support", "ouroboros_controllers/support"),
        # the tutor's manual (help/ has a link to it, which Windows can't follow)
        ("README.md", "ouroboros_controllers/help"))],
    # PySide6.QtSvg: Qt needs it to show the SVG icon
    hiddenimports=["rtmidi", "PySide6.QtSvg", "ouroboros_controllers.midi_portable"],
    excludes=["tkinter", "PIL", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Ouroboros Controllers", console=False,
          icon=icon if os.path.exists(icon) else None)
coll = COLLECT(exe, a.binaries, a.datas, name="Ouroboros Controllers")
if mac:
    app = BUNDLE(
        coll,
        name="Ouroboros Controllers.app",
        icon=icon if os.path.exists(icon) else None,
        bundle_identifier="net.williammaitland.ouroboros-controllers",
        version=version,
        info_plist={
            "CFBundleName": "Ouroboros Controllers",
            "CFBundleDisplayName": "Ouroboros Controllers",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.music",
        },
    )
