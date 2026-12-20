"""Main window: MIDImix, MPD218, MC6 Pro, Ouroboros and Bitwig tabs. Remembers your work."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QMainWindow, QTabWidget, QWidget, QVBoxLayout, QHBoxLayout,
                               QGroupBox, QFormLayout, QComboBox, QLineEdit, QPushButton, QLabel,
                               QFileDialog, QMessageBox, QPlainTextEdit, QCheckBox)

from .. import bitwig, mc6pro, __version__
from ..midimix import MidimixPreset, CMD_WRITE, CMD_DUMP
from ..mpd218 import Mpd218Preset
from ..support import add_support_actions
from ..tutor import add_tutor_action
from .midimix_editor import MidimixEditor
from .mpd218_editor import Mpd218Editor
from .mc6pro_editor import Mc6ProEditor
from .ouroboros_tab import OuroborosTab

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ouroboros-controllers"
SESSION = CONFIG_DIR / "session.json"
# Before 2.0 the app was "Akai Configurator"; its session is picked up once.
OLD_SESSION = CONFIG_DIR.parent / "akai-configurator" / "session.json"


class BitwigTab(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        root = QVBoxLayout(self)
        intro = QLabel(
            "Creates Bitwig Studio controller scripts that match the mappings on the device "
            "tabs. After exporting, open Bitwig → Settings → Controllers → <b>Add controller</b> "
            "→ <b>Akai</b> or <b>Morningstar</b> and pick <i>MIDImix (Ouroboros Controllers)</i>, "
            "<i>MPD218 (Ouroboros Controllers)</i> or <i>MC6 Pro (Ouroboros Controllers)</i>, "
            "then choose each device's MIDI in/out port.")
        intro.setWordWrap(True)
        root.addWidget(intro)

        cols = QHBoxLayout()
        mm = QGroupBox("MIDImix in Bitwig")
        f = QFormLayout(mm)
        self.knob_rows = []
        for r, name in enumerate(["Top knob row", "Middle knob row", "Bottom knob row"]):
            c = self._combo(bitwig.MIDIMIX_KNOB_TARGETS)
            self.knob_rows.append(c)
            f.addRow(name + ":", c)
        self.button_rows = []
        for name in ["Mute row", "Rec Arm row", "Solo layer (Solo + Mute row)"]:
            c = self._combo(bitwig.MIDIMIX_BUTTON_TARGETS)
            self.button_rows.append(c)
            f.addRow(name + ":", c)
        self.master = self._combo(bitwig.MIDIMIX_MASTER_TARGETS)
        f.addRow("Master fader:", self.master)
        f.addRow(QLabel("Faders 1-8 → track volume · Bank ◀/▶ → scroll 8 tracks · "
                        "button LEDs follow Bitwig.", objectName="hint", wordWrap=True))
        self.inc_midimix = QCheckBox("Export MIDImix script")
        self.inc_midimix.setChecked(True)
        f.addRow(self.inc_midimix)
        cols.addWidget(mm)

        mp = QGroupBox("MPD218 in Bitwig")
        f = QFormLayout(mp)
        f.addRow(QLabel("Pads play the selected instrument track (notes, aftertouch, "
                        "program changes pass straight through).", objectName="hint",
                        wordWrap=True))
        self.dial_banks = []
        for b in "ABC":
            c = self._combo(bitwig.MPD218_DIAL_TARGETS)
            self.dial_banks.append(c)
            f.addRow(f"Knob bank {b}:", c)
        self.inc_mpd = QCheckBox("Export MPD218 script")
        self.inc_mpd.setChecked(True)
        f.addRow(self.inc_mpd)
        cols.addWidget(mp)

        mc = QGroupBox("MC6 Pro in Bitwig")
        f = QFormLayout(mc)
        f.addRow(QLabel("Each switch's <b>Press</b> message does the action chosen under "
                        "<i>In Bitwig</i> on the MC6 Pro tab. Switches that turn something on "
                        "(play, record, arm, metronome…) light in their LED colour while it's "
                        "on. <b>Bitwig layout</b> on that tab sets up a whole bank.",
                        objectName="hint", wordWrap=True))
        self.inc_mc6 = QCheckBox("Export MC6 Pro script")
        self.inc_mc6.setChecked(True)
        f.addRow(self.inc_mc6)
        cols.addWidget(mc)
        root.addLayout(cols)

        row = QHBoxLayout()
        row.addWidget(QLabel("Bitwig scripts folder:"))
        self.folder = QLineEdit(str(bitwig.DEFAULT_DIR))
        row.addWidget(self.folder, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse)
        row.addWidget(b)
        exp = QPushButton("Export Bitwig scripts")
        exp.setObjectName("primary")
        exp.clicked.connect(self.export)
        row.addWidget(exp)
        root.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        root.addWidget(self.log, 1)

        for c in self.knob_rows + self.button_rows + self.dial_banks + [self.master]:
            c.currentIndexChanged.connect(win.schedule_save)
        self.set_options(bitwig.DEFAULT_OPTIONS)

    @staticmethod
    def _combo(choices: dict) -> QComboBox:
        c = QComboBox()
        for k, v in choices.items():
            c.addItem(v, k)
        return c

    @staticmethod
    def _pick(c: QComboBox, key: str):
        i = c.findData(key)
        if i >= 0:
            c.setCurrentIndex(i)

    def options(self) -> dict:
        return {
            "midimix": {"knob_rows": [c.currentData() for c in self.knob_rows],
                        "button_rows": [c.currentData() for c in self.button_rows],
                        "master": self.master.currentData()},
            "mpd218": {"dial_banks": [c.currentData() for c in self.dial_banks]},
        }

    def set_options(self, o: dict):
        mm = {**bitwig.DEFAULT_OPTIONS["midimix"], **o.get("midimix", {})}
        for c, k in zip(self.knob_rows, mm["knob_rows"]):
            self._pick(c, k)
        for c, k in zip(self.button_rows, mm["button_rows"]):
            self._pick(c, k)
        self._pick(self.master, mm["master"])
        mp = {**bitwig.DEFAULT_OPTIONS["mpd218"], **o.get("mpd218", {})}
        for c, k in zip(self.dial_banks, mp["dial_banks"]):
            self._pick(c, k)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Bitwig controller scripts folder",
                                             self.folder.text())
        if d:
            self.folder.setText(d)

    def export(self):
        try:
            files, warnings = bitwig.export(
                Path(self.folder.text()).expanduser(),
                self.win.midimix.preset if self.inc_midimix.isChecked() else None,
                self.win.mpd218.preset if self.inc_mpd.isChecked() else None,
                self.options(),
                self.win.mc6.bank if self.inc_mc6.isChecked() else None)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Export failed", str(e))
            return
        text = "Written:\n" + "\n".join(f"  {p}" for p in files)
        if warnings:
            text += "\n\nCheck these:\n" + "\n".join(f"  ⚠ {w}" for w in warnings)
        text += ("\n\nIn Bitwig: Settings → Controllers → Add controller → Akai or Morningstar. "
                 "If Bitwig was open, it reloads scripts automatically.\nRemember to send the "
                 "matching presets to the hardware from the MIDImix, MPD218 and MC6 Pro tabs.")
        self.log.setPlainText(text)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Ouroboros Controllers {__version__} — MIDImix, MPD218 & MC6 Pro")
        self.settings = {"midimix_write_cmd": CMD_WRITE}
        self._save_timer = QTimer(self, singleShot=True, interval=800)
        self._save_timer.timeout.connect(self.save_session)

        self.tabs = QTabWidget()
        self.midimix = MidimixEditor()
        self.mpd218 = Mpd218Editor()
        self.mc6 = Mc6ProEditor()
        self.bitwig = BitwigTab(self)
        self.ouroboros = OuroborosTab(self)
        self.tabs.addTab(self.midimix, "MIDImix")
        self.tabs.addTab(self.mpd218, "MPD218")
        self.tabs.addTab(self.mc6, "MC6 Pro")
        self.tabs.addTab(self.ouroboros, "Ouroboros")
        self.tabs.addTab(self.bitwig, "Bitwig")
        self.setCentralWidget(self.tabs)
        self.midimix.changed.connect(self.schedule_save)
        self.mpd218.changed.connect(self.schedule_save)
        self.mc6.changed.connect(self.schedule_save)

        menu = self.menuBar().addMenu("&Options")
        self.alt_cmd = QAction("MIDImix: send using the file's dump command (0x67) instead of 0x64",
                               self, checkable=True)
        self.alt_cmd.setToolTip("Try this if the MIDImix ignores presets sent with the default.")
        self.alt_cmd.toggled.connect(self._toggle_cmd)
        menu.addAction(self.alt_cmd)
        about = self.menuBar().addMenu("&Help")
        about.addAction("About", self._about)
        add_tutor_action(about, self, "Ouroboros Controllers", "ouroboros_controllers", "ouroboros-controllers")
        add_support_actions(about, self, "Ouroboros Controllers")

        self.statusBar().showMessage("Your work is saved automatically and restored next time.")
        self.resize(1280, 820)
        self.load_session()

    def _toggle_cmd(self, on):
        self.settings["midimix_write_cmd"] = CMD_DUMP if on else CMD_WRITE
        self.schedule_save()

    def _about(self):
        QMessageBox.about(self, "Ouroboros Controllers",
                          "Set up the Akai MIDImix and MPD218 and the Morningstar MC6 Pro on "
                          "Linux: edit, save and send presets and banks, map them to the "
                          "Ouroboros looper, and generate matching Bitwig Studio controller "
                          "scripts.\n\n"
                          ".mpd218 and .midimix files are compatible with Akai's own editors. "
                          "MC6 Pro banks are written with Morningstar's published SysEx.\n"
                          f"Session file: {SESSION}")

    def schedule_save(self, *_):
        self._save_timer.start()

    def save_session(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = {"midimix": self.midimix.preset.to_dict(), "mpd218": self.mpd218.preset.to_dict(),
                "mc6pro": self.mc6.bank.to_dict(),
                "bitwig": self.bitwig.options(), "bitwig_folder": self.bitwig.folder.text(),
                "settings": self.settings, "ouroboros": self.ouroboros.state()}
        SESSION.write_text(json.dumps(data, indent=1))

    def load_session(self):
        src = SESSION if SESSION.exists() else OLD_SESSION
        if not src.exists():
            return
        try:
            data = json.loads(src.read_text())
            self.midimix.set_preset(MidimixPreset.from_dict(data["midimix"]))
            self.mpd218.set_preset(Mpd218Preset.from_dict(data["mpd218"]))
            if "mc6pro" in data:
                self.mc6.set_bank(mc6pro.Bank.from_dict(data["mc6pro"]))
            self.bitwig.set_options(data.get("bitwig", {}))
            folder = data.get("bitwig_folder", str(bitwig.DEFAULT_DIR))
            if Path(folder).expanduser() == bitwig.OLD_DIR:
                folder = str(bitwig.DEFAULT_DIR)
            self.bitwig.folder.setText(folder)
            self.settings.update(data.get("settings", {}))
            if "ouroboros" in data:
                self.ouroboros.set_state(data["ouroboros"])
            self.alt_cmd.setChecked(self.settings.get("midimix_write_cmd") == CMD_DUMP)
        except Exception as e:  # noqa: BLE001
            self.statusBar().showMessage(f"Could not restore last session: {e}")

    def closeEvent(self, ev):
        self.save_session()
        super().closeEvent(ev)
