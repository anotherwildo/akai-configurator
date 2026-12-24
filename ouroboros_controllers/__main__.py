import sys
from pathlib import Path


def main() -> int:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from .gui.common import STYLE
    from .gui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Ouroboros Controllers")
    app.setDesktopFileName("ouroboros-controllers")
    icon = Path(__file__).resolve().parent / "icons" / "ouroboros-controllers.svg"
    if icon.exists():            # in the macOS and Windows apps; Linux has it in the theme
        app.setWindowIcon(QIcon(str(icon)))
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
