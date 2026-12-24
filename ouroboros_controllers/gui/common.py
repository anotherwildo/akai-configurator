"""Shared widgets: clickable control tiles, device connection bar, helpers."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QThread, QObject
from PySide6.QtWidgets import (QToolButton, QWidget, QHBoxLayout, QComboBox, QPushButton,
                               QLabel, QSpinBox, QMessageBox, QSizePolicy)

from .. import midi_io

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(n: int) -> str:
    """MIDI note name with middle C (60) = C3, as Akai and Bitwig show it."""
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 2}"


STYLE = """
QWidget { background: #1e1f22; color: #e6e6e6; font-size: 10pt; }
QTabWidget::pane { border: 1px solid #3a3c40; }
QTabBar::tab { background: #2a2c30; padding: 8px 18px; border: 1px solid #3a3c40; }
QTabBar::tab:selected { background: #3a3d42; color: #ffb347; }
QGroupBox { border: 1px solid #3a3c40; border-radius: 6px; margin-top: 14px; padding: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #ffb347; }
QPushButton { background: #33363b; border: 1px solid #4a4d52; border-radius: 4px; padding: 6px 12px; }
QPushButton:hover { background: #3f4349; }
QPushButton#primary { background: #b8650f; border-color: #e07d12; color: white; }
QPushButton#primary:hover { background: #d0741a; }
QComboBox, QSpinBox, QLineEdit { background: #2a2c30; border: 1px solid #4a4d52;
    border-radius: 4px; padding: 3px 6px; min-height: 22px; }
QRadioButton::indicator, QCheckBox::indicator { width: 13px; height: 13px;
    border: 1px solid #8a8d92; background: #2a2c30; }
QRadioButton::indicator { border-radius: 7px; }
QCheckBox::indicator { border-radius: 3px; }
QRadioButton::indicator:checked, QCheckBox::indicator:checked { background: #ffb347;
    border-color: #ffb347; }
QLabel#hint { color: #9aa0a6; }
QLabel#warn { color: #ffcc66; }
QToolButton[tile="true"] { background: #2b2d31; border: 2px solid #44474c; color: #d8d8d8;
    font-size: 8pt; }
QToolButton[tile="true"]:hover { border-color: #777; }
QToolButton[tile="true"]:checked { border-color: #ffb347; background: #3b3222; color: white; }
QToolButton[kind="knob"] { border-radius: 27px; min-width: 50px; max-width: 50px;
    min-height: 50px; max-height: 50px; }
QToolButton[kind="fader"] { border-radius: 6px; min-width: 50px; max-width: 50px;
    min-height: 110px; border-style: double; border-width: 4px; }
QToolButton[kind="mute"] { border-radius: 4px; min-width: 50px; max-width: 50px; min-height: 30px;
    border-color: #8a6a1f; }
QToolButton[kind="rec"] { border-radius: 4px; min-width: 50px; max-width: 50px; min-height: 30px;
    border-color: #8a2f2f; }
QToolButton[kind="solo"] { border-radius: 4px; min-width: 50px; max-width: 50px; min-height: 30px;
    border-color: #2f7a4a; }
QToolButton[kind="fixed"] { border-radius: 4px; min-width: 50px; min-height: 30px; color: #777; }
QToolButton[kind="pad"] { border-radius: 8px; min-width: 78px; min-height: 70px; font-size: 9pt; }
QToolButton[kind="dial"] { border-radius: 31px; min-width: 58px; max-width: 58px;
    min-height: 58px; max-height: 58px; }
"""


class Tile(QToolButton):
    """A clickable picture of one hardware control."""

    def __init__(self, kind: str, ident, parent=None):
        super().__init__(parent)
        self.ident = ident
        self.setProperty("tile", True)
        self.setProperty("kind", kind)
        self.setCheckable(kind != "fixed")
        self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)


class _Worker(QObject):
    done = Signal(object, object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(), None)
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.done.emit(None, e)


def run_async(parent, fn, on_done):
    """Run fn() off the UI thread; call on_done(result, error) on the UI thread."""
    thread = QThread(parent)
    worker = _Worker(fn)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)

    def finish(res, err):
        thread.quit()
        thread.wait()
        worker.deleteLater()
        thread.deleteLater()
        on_done(res, err)

    worker.done.connect(finish)
    parent._keep = getattr(parent, "_keep", []) + [(thread, worker)]
    thread.start()


class PortBar(QWidget):
    """Port picker + Read/Send buttons shown under each device editor."""
    read_clicked = Signal()
    send_clicked = Signal()

    def __init__(self, keywords: list[str], with_slot: bool = False, parent=None):
        super().__init__(parent)
        self.keywords = keywords
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel("MIDI port:"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(260)
        lay.addWidget(self.combo)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        lay.addWidget(refresh)
        self.slot = None
        if with_slot:
            lay.addWidget(QLabel("Device preset:"))
            self.slot = QSpinBox()
            self.slot.setRange(1, 16)
            lay.addWidget(self.slot)
        lay.addStretch(1)
        self.read_btn = QPushButton("Read from device")
        self.read_btn.clicked.connect(self.read_clicked)
        self.send_btn = QPushButton("Send to device")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self.send_clicked)
        lay.addWidget(self.read_btn)
        lay.addWidget(self.send_btn)
        self.refresh()

    def refresh(self):
        self.combo.clear()
        try:
            ports = midi_io.list_ports()
        except Exception as e:  # noqa: BLE001
            self.combo.addItem("amidi not available" if midi_io.AMIDI else "MIDI not available", None)
            self.combo.setToolTip(str(e))
            return
        if not ports:
            self.combo.addItem("No MIDI devices found", None)
            return
        best = 0
        for i, p in enumerate(ports):
            self.combo.addItem(str(p), p.device)
            low = p.name.lower().replace(" ", "")
            if any(k in low for k in self.keywords):
                best = i
        self.combo.setCurrentIndex(best)

    def port(self, parent) -> str | None:
        dev = self.combo.currentData()
        if not dev:
            QMessageBox.warning(parent, "No MIDI port",
                                "No controller port is selected. Plug the controller in, click "
                                "Refresh and choose it from the list."
                                + ("\n\nIf the list says 'amidi not available', install alsa-utils."
                                   if midi_io.AMIDI else ""))
        return dev

    def busy(self, on: bool):
        self.read_btn.setEnabled(not on)
        self.send_btn.setEnabled(not on)
