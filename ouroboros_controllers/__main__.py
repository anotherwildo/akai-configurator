import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication
    from .gui.common import STYLE
    from .gui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Ouroboros Controllers")
    app.setDesktopFileName("ouroboros-controllers")
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
