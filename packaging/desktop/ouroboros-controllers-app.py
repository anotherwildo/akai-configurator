"""Starts Ouroboros Controllers in the packaged macOS and Windows apps."""
import sys


def selftest() -> int:
    """`"Ouroboros Controllers" --selftest [log file]`: check that everything the app
    needs is in the package (the build runs this; it needs no MIDI gear or screen). A
    Windows app has no console, so what it finds can go in a file."""
    import faulthandler
    import os
    import tempfile
    from pathlib import Path
    log = open(sys.argv[2], "w", encoding="utf-8", buffering=1) if len(sys.argv) > 2 else sys.stdout
    if log:
        faulthandler.enable(log)

    def say(text):
        if log:
            print(text, file=log, flush=True)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()     # leave the real work alone
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    import ouroboros_controllers as pkg
    from ouroboros_controllers import bitwig, midi_io, tutor
    from ouroboros_controllers.gui import main_window
    from ouroboros_controllers.gui.common import STYLE
    from ouroboros_controllers.support import IMAGE
    qInstallMessageHandler(lambda _kind, _where, text: say(f"Qt: {text}"))
    app = QApplication([])
    app.setStyleSheet(STYLE)
    icon = QIcon(str(Path(pkg.__file__).parent / "icons" / "ouroboros-controllers.svg")).pixmap(64, 64)
    say(f"MIDI ports: {[str(p) for p in midi_io.list_ports()]}")
    win = main_window.MainWindow()
    win.show()
    app.processEvents()
    say(f"Bitwig scripts: {bitwig.DEFAULT_DIR}")
    win.bitwig.folder.setText(os.path.join(os.environ["XDG_CONFIG_HOME"], "Bitwig"))
    win.bitwig.export()
    win.close()
    again = main_window.MainWindow()
    checks = {"icon": not icon.isNull() and icon.toImage().pixelColor(32, 60).alpha() > 0,
              "support image": IMAGE.is_file(),
              "manual": bool(tutor.find_docs("ouroboros_controllers", "ouroboros-controllers")),
              "Bitwig scripts": len(list(Path(win.bitwig.folder.text()).glob("*.control.js"))) >= 2,
              "saved work": again.bitwig.folder.text() == win.bitwig.folder.text()}
    again.close()
    app.aboutToQuit.emit()           # waits for the tutor's check
    bad = [k for k, ok in checks.items() if not ok]
    say(f"Ouroboros Controllers {pkg.__version__}: "
        + (f"FAILED: {', '.join(bad)}" if bad else "all good"))
    return 1 if bad else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    from ouroboros_controllers.__main__ import main
    sys.exit(main())
