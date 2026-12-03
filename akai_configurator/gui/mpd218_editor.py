"""MPD218 editor tab."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QGridLayout, QVBoxLayout, QHBoxLayout, QGroupBox,
                               QLabel, QSpinBox, QComboBox, QFormLayout, QButtonGroup,
                               QPushButton, QLineEdit, QFileDialog, QMessageBox, QInputDialog,
                               QStackedWidget, QRadioButton)

from .. import midi_io
from ..mpd218 import (Mpd218Preset, PAD_TYPES, TRIGGERS, AFTERTOUCH, DIAL_TYPES, DIVISIONS,
                      SWINGS, MPC_NOTES)
from .common import Tile, PortBar, run_async, note_name

PAD_TYPE_SHORT = ["Note", "Prog", "Bank"]
DIAL_TYPE_SHORT = ["CC", "AT", "NRPN", "Rel"]


def _bank_selector(label, callback):
    box = QHBoxLayout()
    box.addWidget(QLabel(label))
    group = QButtonGroup(box)
    for i, name in enumerate("ABC"):
        rb = QRadioButton(f"Bank {name}")
        rb.setChecked(i == 0)
        group.addButton(rb, i)
        box.addWidget(rb)
    box.addStretch(1)
    group.idClicked.connect(callback)
    return box, group


class Mpd218Editor(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.preset = Mpd218Preset()
        self.pad_bank = 0
        self.dial_bank = 0
        self.current = ("pad", 0)
        self._loading = False

        root = QVBoxLayout(self)

        # ---------- preset header ----------
        head = QGroupBox("Preset")
        hl = QHBoxLayout(head)
        self.name = QLineEdit()
        self.name.setMaxLength(8)
        self.name.setFixedWidth(110)
        self.tempo = QSpinBox()
        self.tempo.setRange(30, 300)
        self.tempo.setSuffix(" BPM")
        self.division = QComboBox()
        self.division.addItems(DIVISIONS)
        self.swing = QComboBox()
        self.swing.addItems([f"{s}%" if s != 50 else "Off (50%)" for s in SWINGS])
        for lbl, w in (("Name:", self.name), ("Note-repeat tempo:", self.tempo),
                       ("Division:", self.division), ("Swing:", self.swing)):
            hl.addWidget(QLabel(lbl))
            hl.addWidget(w)
            hl.addSpacing(10)
        hl.addStretch(1)
        self.name.textEdited.connect(self._header_edited)
        self.tempo.valueChanged.connect(self._header_edited)
        self.division.currentIndexChanged.connect(self._header_edited)
        self.swing.currentIndexChanged.connect(self._header_edited)
        root.addWidget(head)

        top = QHBoxLayout()
        root.addLayout(top, 1)
        self.group = QButtonGroup(self)

        # ---------- knobs ----------
        hw = QVBoxLayout()
        knobs = QGroupBox("Knobs")
        kl = QVBoxLayout(knobs)
        sel, self.dial_group = _bank_selector("Knob bank:", self._set_dial_bank)
        kl.addLayout(sel)
        kg = QGridLayout()
        self.dial_tiles = []
        for i in range(6):
            t = Tile("dial", i)
            t.clicked.connect(lambda _=False, i=i: self.select(("dial", i)))
            self.group.addButton(t)
            self.dial_tiles.append(t)
            kg.addWidget(t, i // 3, i % 3, Qt.AlignCenter)
        kl.addLayout(kg)
        hw.addWidget(knobs)

        # ---------- pads ----------
        pads = QGroupBox("Pads  —  laid out as on the unit (pad 1 bottom-left)")
        pl = QVBoxLayout(pads)
        sel, self.pad_group = _bank_selector("Pad bank:", self._set_pad_bank)
        pl.addLayout(sel)
        pg = QGridLayout()
        self.pad_tiles = []
        for i in range(16):
            t = Tile("pad", i)
            t.clicked.connect(lambda _=False, i=i: self.select(("pad", i)))
            self.group.addButton(t)
            self.pad_tiles.append(t)
            pg.addWidget(t, 3 - i // 4, i % 4)
        pl.addLayout(pg)
        hw.addWidget(pads, 1)
        top.addLayout(hw, 3)

        # ---------- properties ----------
        side = QVBoxLayout()
        props = QGroupBox("Selected control")
        pv = QVBoxLayout(props)
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 12pt; font-weight: bold;")
        pv.addWidget(self.title)
        self.stack = QStackedWidget()
        pv.addWidget(self.stack)

        padw = QWidget()
        pf = QFormLayout(padw)
        self.p_type = QComboBox()
        self.p_type.addItems(PAD_TYPES)
        self.p_ch = QSpinBox()
        self.p_ch.setRange(1, 16)
        self.p_note = QSpinBox()
        self.p_note.setRange(0, 127)
        self.p_note_name = QLabel()
        self.p_note_name.setObjectName("hint")
        self.p_trig = QComboBox()
        self.p_trig.addItems(TRIGGERS)
        self.p_at = QComboBox()
        self.p_at.addItems(AFTERTOUCH)
        self.p_prog = QSpinBox()
        self.p_prog.setRange(0, 127)
        self.p_msb = QSpinBox()
        self.p_msb.setRange(0, 127)
        self.p_lsb = QSpinBox()
        self.p_lsb.setRange(0, 127)
        self.pad_rows = {}
        for lbl, w in (("Type:", self.p_type), ("MIDI channel:", self.p_ch),
                       ("Note:", self.p_note), ("", self.p_note_name), ("Trigger:", self.p_trig),
                       ("Aftertouch:", self.p_at), ("Program:", self.p_prog),
                       ("Bank MSB:", self.p_msb), ("Bank LSB:", self.p_lsb)):
            pf.addRow(lbl, w)
            self.pad_rows[w] = pf
        for w in (self.p_type, self.p_trig, self.p_at):
            w.currentIndexChanged.connect(self._edited)
        for w in (self.p_ch, self.p_note, self.p_prog, self.p_msb, self.p_lsb):
            w.valueChanged.connect(self._edited)
        self.stack.addWidget(padw)

        dialw = QWidget()
        df = QFormLayout(dialw)
        self.d_type = QComboBox()
        self.d_type.addItems(DIAL_TYPES)
        self.d_ch = QSpinBox()
        self.d_ch.setRange(1, 16)
        self.d_cc = QSpinBox()
        self.d_cc.setRange(0, 127)
        self.d_min = QSpinBox()
        self.d_min.setRange(0, 127)
        self.d_max = QSpinBox()
        self.d_max.setRange(0, 127)
        self.d_msb = QSpinBox()
        self.d_msb.setRange(0, 127)
        self.d_lsb = QSpinBox()
        self.d_lsb.setRange(0, 127)
        self.d_val = QSpinBox()
        self.d_val.setRange(0, 127)
        for lbl, w in (("Type:", self.d_type), ("MIDI channel:", self.d_ch), ("CC:", self.d_cc),
                       ("Minimum:", self.d_min), ("Maximum:", self.d_max),
                       ("NRPN MSB:", self.d_msb), ("NRPN LSB:", self.d_lsb),
                       ("NRPN value:", self.d_val)):
            df.addRow(lbl, w)
            self.pad_rows[w] = df
        self.d_type.currentIndexChanged.connect(self._edited)
        for w in (self.d_ch, self.d_cc, self.d_min, self.d_max, self.d_msb, self.d_lsb, self.d_val):
            w.valueChanged.connect(self._edited)
        self.stack.addWidget(dialw)
        side.addWidget(props)

        tools = QGroupBox("Bulk tools (current pad bank)")
        tl = QVBoxLayout(tools)
        for text, fn in (("Chromatic notes from…", self._chromatic),
                         ("Akai MPC drum layout", self._mpc),
                         ("Set all pads to channel…", self._pads_channel),
                         ("Set all knobs (all banks) to channel…", self._dials_channel),
                         ("Reset whole preset to defaults", self._defaults)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            tl.addWidget(b)
        side.addWidget(tools)
        side.addStretch(1)
        top.addLayout(side, 1)

        # ---------- files + device ----------
        bottom = QHBoxLayout()
        for text, fn in (("Open .mpd218…", self.open_file), ("Save .mpd218…", self.save_file)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bottom.addWidget(b)
        self.portbar = PortBar(["mpd218"], with_slot=True)
        self.portbar.slot.valueChanged.connect(self._slot_changed)
        self.portbar.read_clicked.connect(self.read_device)
        self.portbar.send_clicked.connect(self.send_device)
        bottom.addWidget(self.portbar, 1)
        root.addLayout(bottom)

        self.set_preset(self.preset)

    # ---------- display ----------
    def set_preset(self, p: Mpd218Preset):
        self.preset = p
        self._loading = True
        self.name.setText(p.name)
        self.tempo.setValue(p.tempo)
        self.division.setCurrentIndex(min(p.division, len(DIVISIONS) - 1))
        self.swing.setCurrentIndex(SWINGS.index(p.swing) if p.swing in SWINGS else 0)
        self.portbar.slot.setValue(p.slot)
        self._loading = False
        self.refresh_tiles()
        self.select(self.current)

    def refresh_tiles(self):
        for i, t in enumerate(self.pad_tiles):
            p = self.preset.pads[self.pad_bank][i]
            if p.type == 0:
                body = f"{note_name(p.note)} ({p.note})"
            elif p.type == 1:
                body = f"PC {p.program}"
            else:
                body = f"Bank {p.msb}/{p.lsb}\nPC {p.program}"
            t.setText(f"PAD {i + 1}\n{body}\nch {p.channel}")
        for i, t in enumerate(self.dial_tiles):
            d = self.preset.dials[self.dial_bank][i]
            num = d.cc if d.type in (0, 3) else (f"{d.msb}/{d.lsb}" if d.type == 2 else "")
            t.setText(f"K{i + 1}\n{DIAL_TYPE_SHORT[d.type % 4]} {num}\nch{d.channel}")

    def select(self, ident):
        self.current = ident
        kind, i = ident
        tiles = self.pad_tiles if kind == "pad" else self.dial_tiles
        tiles[i].setChecked(True)
        self._loading = True
        if kind == "pad":
            p = self.preset.pads[self.pad_bank][i]
            self.title.setText(f"Pad {i + 1}  ·  bank {'ABC'[self.pad_bank]}")
            self.stack.setCurrentIndex(0)
            self.p_type.setCurrentIndex(min(p.type, 2))
            self.p_ch.setValue(max(1, p.channel))
            self.p_note.setValue(p.note)
            self.p_trig.setCurrentIndex(min(p.trigger, 1))
            self.p_at.setCurrentIndex(min(p.aftertouch, 2))
            self.p_prog.setValue(p.program)
            self.p_msb.setValue(p.msb)
            self.p_lsb.setValue(p.lsb)
        else:
            d = self.preset.dials[self.dial_bank][i]
            self.title.setText(f"Knob {i + 1}  ·  bank {'ABC'[self.dial_bank]}")
            self.stack.setCurrentIndex(1)
            self.d_type.setCurrentIndex(min(d.type, 3))
            self.d_ch.setValue(max(1, d.channel))
            self.d_cc.setValue(d.cc)
            self.d_min.setValue(d.min)
            self.d_max.setValue(d.max)
            self.d_msb.setValue(d.msb)
            self.d_lsb.setValue(d.lsb)
            self.d_val.setValue(d.value)
        self._loading = False
        self._update_visibility()

    def _show(self, w, on):
        form = self.pad_rows[w]
        form.setRowVisible(w, on)

    def _update_visibility(self):
        t = self.p_type.currentIndex()
        for w in (self.p_note, self.p_note_name, self.p_trig, self.p_at):
            self._show(w, t == 0)
        self._show(self.p_prog, t in (1, 2))
        self._show(self.p_msb, t == 2)
        self._show(self.p_lsb, t == 2)
        self.p_note_name.setText(note_name(self.p_note.value()))
        d = self.d_type.currentIndex()
        self._show(self.d_cc, d in (0, 3))
        self._show(self.d_min, d in (0, 1))
        self._show(self.d_max, d in (0, 1))
        for w in (self.d_msb, self.d_lsb, self.d_val):
            self._show(w, d == 2)

    # ---------- edits ----------
    def _header_edited(self):
        if self._loading:
            return
        self.preset.name = self.name.text()
        self.preset.tempo = self.tempo.value()
        self.preset.division = self.division.currentIndex()
        self.preset.swing = SWINGS[self.swing.currentIndex()]
        self.changed.emit()

    def _slot_changed(self, v):
        if not self._loading:
            self.preset.slot = v
            self.changed.emit()

    def _edited(self):
        if self._loading:
            return
        kind, i = self.current
        if kind == "pad":
            p = self.preset.pads[self.pad_bank][i]
            p.type, p.channel, p.note = self.p_type.currentIndex(), self.p_ch.value(), self.p_note.value()
            p.trigger, p.aftertouch = self.p_trig.currentIndex(), self.p_at.currentIndex()
            p.program, p.msb, p.lsb = self.p_prog.value(), self.p_msb.value(), self.p_lsb.value()
        else:
            d = self.preset.dials[self.dial_bank][i]
            d.type, d.channel, d.cc = self.d_type.currentIndex(), self.d_ch.value(), self.d_cc.value()
            d.min, d.max = self.d_min.value(), self.d_max.value()
            d.msb, d.lsb, d.value = self.d_msb.value(), self.d_lsb.value(), self.d_val.value()
        self._update_visibility()
        self.refresh_tiles()
        self.changed.emit()

    def _set_pad_bank(self, b):
        self.pad_bank = b
        self.refresh_tiles()
        self.select(("pad", self.current[1] if self.current[0] == "pad" else 0))

    def _set_dial_bank(self, b):
        self.dial_bank = b
        self.refresh_tiles()
        self.select(("dial", self.current[1] if self.current[0] == "dial" else 0))

    def _bulk_done(self):
        self.refresh_tiles()
        self.select(self.current)
        self.changed.emit()

    def _chromatic(self):
        start, ok = QInputDialog.getInt(self, "Chromatic pads",
                                        "Note for pad 1 (36 = C1, the usual kick):", 36, 0, 112)
        if ok:
            for i, p in enumerate(self.preset.pads[self.pad_bank]):
                p.type, p.note = 0, start + i
            self._bulk_done()

    def _mpc(self):
        for p, n in zip(self.preset.pads[self.pad_bank], MPC_NOTES):
            p.type, p.note = 0, n
        self._bulk_done()

    def _pads_channel(self):
        ch, ok = QInputDialog.getInt(self, "Pad channel", "MIDI channel (10 = drums):", 10, 1, 16)
        if ok:
            for p in self.preset.pads[self.pad_bank]:
                p.channel = ch
            self._bulk_done()

    def _dials_channel(self):
        ch, ok = QInputDialog.getInt(self, "Knob channel", "MIDI channel:", 1, 1, 16)
        if ok:
            for bank in self.preset.dials:
                for d in bank:
                    d.channel = ch
            self._bulk_done()

    def _defaults(self):
        self.set_preset(Mpd218Preset(slot=self.preset.slot))
        self.changed.emit()

    # ---------- files ----------
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open MPD218 preset", "",
                                              "MPD218 presets (*.mpd218 *.syx);;All files (*)")
        if not path:
            return
        try:
            with open(path, "rb") as f:
                self.set_preset(Mpd218Preset.from_sysex(f.read()))
            self.changed.emit()
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Could not open", str(e))

    def save_file(self):
        name = (self.preset.name.strip() or "preset").replace(" ", "_")
        path, _ = QFileDialog.getSaveFileName(self, "Save MPD218 preset", f"{name}.mpd218",
                                              "MPD218 preset (*.mpd218);;SysEx (*.syx)")
        if path:
            with open(path, "wb") as f:
                f.write(self.preset.to_sysex())

    # ---------- device ----------
    def send_device(self):
        port = self.portbar.port(self)
        if not port:
            return
        slot = self.portbar.slot.value()
        if QMessageBox.question(
                self, "Send to MPD218",
                f"This overwrites preset {slot} on the MPD218 with “{self.preset.name}”. "
                "Continue?") != QMessageBox.Yes:
            return
        data = self.preset.to_sysex(slot)
        self.portbar.busy(True)

        def done(_, err):
            self.portbar.busy(False)
            if err:
                QMessageBox.critical(self, "Send failed", str(err))
            else:
                self.window().statusBar().showMessage(
                    f"Sent to MPD218 preset {slot}. Select it on the unit with "
                    f"Prog Select + pad {slot}.", 10000)
        run_async(self, lambda: midi_io.send(port, data), done)

    def read_device(self):
        port = self.portbar.port(self)
        if not port:
            return
        slot = self.portbar.slot.value()
        self.portbar.busy(True)

        def done(raw, err):
            self.portbar.busy(False)
            if err:
                QMessageBox.critical(self, "Read failed", str(err))
                return
            try:
                self.set_preset(Mpd218Preset.from_sysex(raw))
                self.changed.emit()
                self.window().statusBar().showMessage(f"Read preset {slot} from the MPD218.", 6000)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Unexpected reply", f"{e}\n\nReceived {len(raw)} bytes.")
        run_async(self, lambda: midi_io.request(port, Mpd218Preset.query_message(slot)), done)
