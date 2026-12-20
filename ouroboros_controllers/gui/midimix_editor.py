"""MIDImix editor tab."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QGridLayout, QVBoxLayout, QHBoxLayout, QGroupBox,
                               QLabel, QSpinBox, QComboBox, QFormLayout, QButtonGroup,
                               QPushButton, QCheckBox, QFileDialog, QMessageBox, QInputDialog)

from .. import midi_io
from ..midimix import MidimixPreset, BUTTON_ROWS, CMD_WRITE, CMD_DUMP
from .common import Tile, PortBar, run_async, note_name


class MidimixEditor(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.preset = MidimixPreset()
        self.current = None          # ("knob", strip, row) | ("fader", i) | ("button", row, strip)
        self.tiles: dict[tuple, Tile] = {}
        self._loading = False

        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top, 1)

        # ---------- hardware picture ----------
        hw = QGroupBox("MIDImix  —  click a control to edit it")
        grid = QGridLayout(hw)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for s in range(8):
            grid.addWidget(QLabel(f"<b>{s + 1}</b>", alignment=Qt.AlignCenter), 0, s, Qt.AlignCenter)
            for r in range(3):
                self._add(grid, ("knob", s, r), "knob", r + 1, s)
            self._add(grid, ("button", 0, s), "mute", 4, s)
            self._add(grid, ("button", 1, s), "rec", 5, s)
            self._add(grid, ("fader", s), "fader", 6, s)
        side = QVBoxLayout()
        for name in ("Bank ◀", "Bank ▶", "Solo"):
            t = Tile("fixed", None)
            t.setText(name)
            t.setToolTip("Fixed in hardware (notes 25 / 26 / 27). Not part of a preset.")
            side.addWidget(t)
        side.addStretch(1)
        grid.addLayout(side, 1, 8, 4, 1)
        self._add(grid, ("fader", 8), "fader", 6, 8)
        grid.addWidget(QLabel("Master", alignment=Qt.AlignCenter), 7, 8)

        self.solo_layer = QCheckBox("Show Solo layer (what the Mute row sends while Solo is held)")
        self.solo_layer.toggled.connect(self._toggle_layer)
        grid.addWidget(self.solo_layer, 8, 0, 1, 9)
        top.addWidget(hw, 3)

        # ---------- properties ----------
        side_panel = QVBoxLayout()
        props = QGroupBox("Selected control")
        form = QFormLayout(props)
        self.title = QLabel("—")
        self.title.setStyleSheet("font-size: 12pt; font-weight: bold;")
        form.addRow(self.title)
        self.kind = QComboBox()
        self.kind.addItems(["CC (control change)", "Note"])
        self.kind.currentIndexChanged.connect(self._edited)
        form.addRow("Sends:", self.kind)
        self.number = QSpinBox()
        self.number.setRange(0, 127)
        self.number.valueChanged.connect(self._edited)
        self.number_hint = QLabel()
        self.number_hint.setObjectName("hint")
        form.addRow("Number:", self.number)
        form.addRow("", self.number_hint)
        self.channel = QSpinBox()
        self.channel.setRange(1, 16)
        self.channel.valueChanged.connect(self._edited)
        form.addRow("MIDI channel:", self.channel)
        side_panel.addWidget(props)

        tools = QGroupBox("Bulk tools")
        tl = QVBoxLayout(tools)
        b = QPushButton("Set every control to one channel…")
        b.clicked.connect(self._all_channel)
        tl.addWidget(b)
        b = QPushButton("Number all knobs and faders from a CC…")
        b.clicked.connect(self._renumber)
        tl.addWidget(b)
        b = QPushButton("Make all buttons send CC")
        b.clicked.connect(lambda: self._buttons_kind(False))
        tl.addWidget(b)
        b = QPushButton("Make all buttons send notes")
        b.clicked.connect(lambda: self._buttons_kind(True))
        tl.addWidget(b)
        b = QPushButton("Reset to Akai factory mapping")
        b.clicked.connect(self._factory)
        tl.addWidget(b)
        side_panel.addWidget(tools)
        self.warn = QLabel()
        self.warn.setObjectName("warn")
        self.warn.setWordWrap(True)
        side_panel.addWidget(self.warn)
        side_panel.addStretch(1)
        top.addLayout(side_panel, 1)

        # ---------- files + device ----------
        bottom = QHBoxLayout()
        for text, fn in (("Open .midimix…", self.open_file), ("Save .midimix…", self.save_file)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bottom.addWidget(b)
        self.portbar = PortBar(["midimix"])
        self.portbar.read_clicked.connect(self.read_device)
        self.portbar.send_clicked.connect(self.send_device)
        bottom.addWidget(self.portbar, 1)
        root.addLayout(bottom)

        self.refresh_tiles()
        self.select(("knob", 0, 0))

    # ---------- tiles ----------
    def _add(self, grid, ident, kind, row, col):
        t = Tile(kind, ident)
        t.clicked.connect(lambda _=False, i=ident: self.select(i))
        self.group.addButton(t)
        self.tiles[ident] = t
        grid.addWidget(t, row, col, Qt.AlignCenter)

    def _toggle_layer(self, on):
        # Re-key the mute-row tiles so they edit row 0 (Mute) or row 2 (Solo layer).
        row_from, row_to = (0, 2) if on else (2, 0)
        for s in range(8):
            tile = self.tiles.pop(("button", row_from, s))
            tile.ident = ("button", row_to, s)
            tile.setProperty("kind", "solo" if on else "mute")
            tile.style().unpolish(tile)
            tile.style().polish(tile)
            tile.clicked.disconnect()
            tile.clicked.connect(lambda _=False, i=("button", row_to, s): self.select(i))
            self.tiles[("button", row_to, s)] = tile
        self.refresh_tiles()
        if self.current and self.current[0] == "button" and self.current[1] == row_from:
            self.select(("button", row_to, self.current[2]))

    def control(self, ident):
        if ident[0] == "knob":
            return self.preset.knobs[ident[1]][ident[2]]
        if ident[0] == "fader":
            return self.preset.faders[ident[1]]
        return self.preset.buttons[ident[1]][ident[2]]

    def refresh_tiles(self):
        for ident, t in self.tiles.items():
            c = self.control(ident)
            t.setText(f"{'NT' if c.is_note else 'CC'}\n{c.number}\nch{c.channel}")
            t.setToolTip(self._name(ident))
        conflicts = self.preset.conflicts()
        self.warn.setText(("⚠ " + "\n⚠ ".join(conflicts)) if conflicts else "")

    def _name(self, ident) -> str:
        if ident[0] == "knob":
            return f"Strip {ident[1] + 1} – knob {['top', 'middle', 'bottom'][ident[2]]}"
        if ident[0] == "fader":
            return "Master fader" if ident[1] == 8 else f"Strip {ident[1] + 1} – fader"
        return f"Strip {ident[2] + 1} – {BUTTON_ROWS[ident[1]]} button"

    def select(self, ident):
        self.current = ident
        tile = self.tiles.get(ident)
        if tile:
            tile.setChecked(True)
        c = self.control(ident)
        self._loading = True
        self.title.setText(self._name(ident))
        self.kind.setEnabled(ident[0] == "button")
        self.kind.setCurrentIndex(1 if c.is_note else 0)
        self.number.setValue(c.number)
        self.channel.setValue(c.channel)
        self._loading = False
        self._hint()

    def _hint(self):
        c = self.control(self.current)
        self.number_hint.setText(f"Note {note_name(c.number)}" if c.is_note else "")

    def _edited(self):
        if self._loading or not self.current:
            return
        c = self.control(self.current)
        c.number = self.number.value()
        c.channel = self.channel.value()
        if self.current[0] == "button":
            c.is_note = self.kind.currentIndex() == 1
        self._hint()
        self.refresh_tiles()
        self.changed.emit()

    # ---------- bulk ----------
    def _all(self):
        for strip in self.preset.knobs:
            yield from strip
        yield from self.preset.faders
        for row in self.preset.buttons:
            yield from row

    def _all_channel(self):
        ch, ok = QInputDialog.getInt(self, "Channel", "MIDI channel for every control:", 1, 1, 16)
        if ok:
            for c in self._all():
                c.channel = ch
            self._after_bulk()

    def _renumber(self):
        start, ok = QInputDialog.getInt(
            self, "Renumber", "First CC number (knobs strip by strip, then faders):\n"
            "33 numbers are used.", 20, 0, 127 - 32)
        if ok:
            n = start
            for strip in self.preset.knobs:
                for c in strip:
                    c.number, c.is_note, n = n, False, n + 1
            for c in self.preset.faders:
                c.number, c.is_note, n = n, False, n + 1
            self._after_bulk()

    def _buttons_kind(self, is_note):
        for row in self.preset.buttons:
            for c in row:
                c.is_note = is_note
        self._after_bulk()

    def _factory(self):
        self.set_preset(MidimixPreset())
        self.changed.emit()

    def _after_bulk(self):
        self.refresh_tiles()
        self.select(self.current)
        self.changed.emit()

    def set_preset(self, p: MidimixPreset):
        self.preset = p
        self.refresh_tiles()
        self.select(self.current or ("knob", 0, 0))

    # ---------- files ----------
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open MIDImix preset", "",
                                              "MIDImix presets (*.midimix *.syx);;All files (*)")
        if not path:
            return
        try:
            with open(path, "rb") as f:
                self.set_preset(MidimixPreset.from_sysex(f.read()))
            self.changed.emit()
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Could not open", str(e))

    def save_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save MIDImix preset", "MyMix.midimix",
                                              "MIDImix preset (*.midimix);;SysEx (*.syx)")
        if not path:
            return
        data = (self.preset.to_write_message() if path.endswith(".syx")
                else self.preset.to_file_bytes())
        with open(path, "wb") as f:
            f.write(data)

    # ---------- device ----------
    def send_device(self):
        port = self.portbar.port(self)
        if not port:
            return
        cmd = self.window().settings.get("midimix_write_cmd", CMD_WRITE)
        data = self.preset.to_write_message(cmd)
        self.portbar.busy(True)

        def done(_, err):
            self.portbar.busy(False)
            if err:
                QMessageBox.critical(self, "Send failed", str(err))
            else:
                self.window().statusBar().showMessage(
                    "Preset sent to the MIDImix. Move a knob to check it took effect.", 8000)
        run_async(self, lambda: midi_io.send(port, data), done)

    def read_device(self):
        port = self.portbar.port(self)
        if not port:
            return
        self.portbar.busy(True)

        def done(raw, err):
            self.portbar.busy(False)
            if err:
                QMessageBox.critical(self, "Read failed", str(err))
                return
            try:
                self.set_preset(MidimixPreset.from_sysex(raw))
                self.changed.emit()
                self.window().statusBar().showMessage("Preset read from the MIDImix.", 6000)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Unexpected reply",
                                    f"{e}\n\nReceived {len(raw)} bytes.")
        run_async(self, lambda: midi_io.request(port, MidimixPreset.query_message()), done)


__all__ = ["MidimixEditor", "CMD_WRITE", "CMD_DUMP"]
