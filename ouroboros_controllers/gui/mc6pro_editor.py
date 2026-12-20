"""MC6 Pro tab: edit a bank of 24 switches and write it to the pedal."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
                               QLabel, QLineEdit, QComboBox, QCheckBox, QPushButton,
                               QTableWidget, QHeaderView, QSpinBox, QFormLayout, QMessageBox,
                               QFileDialog, QButtonGroup, QToolButton, QSizePolicy,
                               QAbstractItemView)

from .. import midi_io, mc6pro as mc, ouroboros as ob
from ..bitwig import MC6_ACTIONS
from .common import PortBar, run_async

BANK_FILTER = "MC6 Pro bank (*.mc6bank *.json)"
WHEN = {mc.PRESS: "Press", mc.LONG_PRESS: "Hold (long press)", 0x02: "Release",
        0x05: "Double tap", 0x0B: "On disengage", 0x0C: "On first engage"}


def swatch(rgb: str, size: int = 14) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(QColor(rgb))
    return QIcon(pix)


def colour_combo() -> QComboBox:
    c = QComboBox()
    for col in mc.COLOURS:
        c.addItem(swatch(col.rgb), col.name, col.index)
    c.setMaxVisibleItems(20)
    return c


def _pick(combo: QComboBox, data):
    i = combo.findData(data)
    combo.setCurrentIndex(max(0, i))


class SwitchTile(QToolButton):
    """One footswitch: its screen (name on its background colour) and LED ring."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(150, 96)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def show_switch(self, idx: int, s: mc.Switch):
        led = mc.COLOUR.get(s.led, mc.COLOUR[mc.BLACK]).rgb
        txt = mc.COLOUR.get(s.text, mc.COLOUR[mc.WHITE]).rgb
        bg = QColor(mc.COLOUR.get(s.background, mc.COLOUR[mc.BLACK]).rgb).darker(160).name()
        if s.background == mc.BLACK:
            bg = "#000000"
        ring = led if s.led != mc.BLACK else "#3a3c40"
        name = s.short.strip() or "—"
        extra = " ⟳" if s.toggle else ""
        self.setText(f"{mc.letter(idx)}{extra}\n{name}")
        self.setToolTip(s.long or name)
        self.setStyleSheet(
            f"QToolButton {{ background: {bg}; color: {txt}; border: 4px solid {ring};"
            f" border-radius: 10px; font-weight: bold; font-size: 10pt; }}"
            f"QToolButton:checked {{ border: 4px solid #ffb347; }}")


class Mc6ProEditor(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bank = mc.ouroboros_bank()
        self.page = 0
        self.current = 0
        self._loading = False

        root = QVBoxLayout(self)
        intro = QLabel(
            "Edit a bank for the <b>Morningstar MC6 Pro</b>: 24 switches on four pages, each "
            "with names, colours and up to 16 messages. <b>Write bank to MC6 Pro</b> replaces "
            "the bank that is <i>showing on the pedal</i>, so pick an empty one there first. "
            "The pedal can't send its messages back, so keep your banks as files (Save as…).")
        intro.setWordWrap(True)
        root.addWidget(intro)

        # ---------- bank bar ----------
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Bank name:"))
        self.bank_name = QLineEdit()
        self.bank_name.setMaxLength(mc.NAME_LEN)
        self.bank_name.setMinimumWidth(220)
        self.bank_name.textEdited.connect(self._bank_name_changed)
        bar.addWidget(self.bank_name)
        for label, tip, fn in (
                ("Ouroboros layout", "The looper bank: tracks, stop/clear, controls and FX, "
                 "on channel 16, with names and colours", self._ouroboros),
                ("Bitwig layout", "Transport, tracks and scenes for Bitwig Studio, on channel "
                 "15; export the script on the Bitwig tab", self._bitwig),
                ("Clear bank", "Empty all 24 switches", self._clear)):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        for label, fn in (("Open…", self.open_file), ("Save as…", self.save_file)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            bar.addWidget(b)
        root.addLayout(bar)

        body = QHBoxLayout()
        root.addLayout(body, 1)

        # ---------- pedal ----------
        pedal = QGroupBox("MC6 Pro")
        pl = QVBoxLayout(pedal)
        pages = QHBoxLayout()
        self.page_group = QButtonGroup(self)
        for p in range(4):
            b = QPushButton(f"Page {p + 1}  ({mc.letter(p * 6)}–{mc.letter(p * 6 + 5)})")
            b.setCheckable(True)
            b.setChecked(p == 0)
            self.page_group.addButton(b, p)
            pages.addWidget(b)
        self.page_group.idClicked.connect(self._set_page)
        for b in self.page_group.buttons():
            b.setStyleSheet("QPushButton:checked { background: #3b3222; border-color: #ffb347;"
                            " color: #ffb347; }")
        pl.addLayout(pages)
        grid = QGridLayout()
        grid.setSpacing(14)
        self.tiles = []
        self.tile_group = QButtonGroup(self)
        for i in range(6):
            t = SwitchTile()
            # The pedal's top row is D E F, the bottom row A B C.
            row, col = (1, i) if i < 3 else (0, i - 3)
            grid.addWidget(t, row, col)
            self.tile_group.addButton(t, i)
            self.tiles.append(t)
        self.tile_group.idClicked.connect(lambda i: self.select(self.page * 6 + i))
        pl.addLayout(grid)
        self.page_hint = QLabel(objectName="hint", wordWrap=True)
        pl.addWidget(self.page_hint)
        pl.addStretch(1)
        body.addWidget(pedal, 0)

        # ---------- selected switch ----------
        sel = QGroupBox("Selected switch")
        sl = QVBoxLayout(sel)
        form = QFormLayout()
        self.title = QLabel()
        form.addRow(self.title)
        self.short = QLineEdit()
        self.toggle_name = QLineEdit()
        self.long = QLineEdit()
        for w in (self.short, self.toggle_name, self.long):
            w.setMaxLength(mc.NAME_LEN)
            w.textEdited.connect(self._edited)
        form.addRow("Name:", self.short)
        form.addRow("Toggle name:", self.toggle_name)
        form.addRow("Long name:", self.long)
        cols = QHBoxLayout()
        self.led, self.text_c, self.bg = colour_combo(), colour_combo(), colour_combo()
        for lbl, w in (("LED", self.led), ("Text", self.text_c), ("Screen", self.bg)):
            cols.addWidget(QLabel(lbl + ":"))
            cols.addWidget(w)
            w.currentIndexChanged.connect(self._edited)
        form.addRow("Colours:", cols)
        flags = QHBoxLayout()
        self.toggle = QCheckBox("Toggle (two positions)")
        self.blink = QCheckBox("Blink")
        for w in (self.toggle, self.blink):
            w.toggled.connect(self._edited)
            flags.addWidget(w)
        flags.addStretch(1)
        form.addRow(flags)
        self.bitwig = QComboBox()
        for k, v in MC6_ACTIONS.items():
            self.bitwig.addItem(v, k)
        self.bitwig.currentIndexChanged.connect(self._edited)
        form.addRow("In Bitwig:", self.bitwig)
        sl.addLayout(form)

        ob_row = QHBoxLayout()
        ob_row.addWidget(QLabel("Ouroboros:"))
        self.ob_press = QComboBox()
        self.ob_hold = QComboBox()
        for c, none in ((self.ob_press, "Press: —"), (self.ob_hold, "Hold: —")):
            c.addItem(none, "")
            for a in ob.PRESS_ACTIONS:
                if mc.ouroboros_action_cc(a.key) is not None:
                    c.addItem(a.label, a.key)
        ob_row.addWidget(self.ob_press, 1)
        ob_row.addWidget(self.ob_hold, 1)
        b = QPushButton("Set")
        b.setToolTip("Replace this switch's messages with the Ouroboros actions "
                     "(CC on channel 16, as Ouroboros expects)")
        b.clicked.connect(self._apply_ouroboros)
        ob_row.addWidget(b)
        sl.addLayout(ob_row)

        sl.addWidget(QLabel("Messages (sent in order):"))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["When", "Type", "Number", "Value", "Channel",
                                              "Position"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        sl.addWidget(self.table, 1)
        mrow = QHBoxLayout()
        for label, fn in (("Add message", self._add_msg), ("Remove", self._remove_msg),
                          ("Copy look to page", self._copy_look)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            mrow.addWidget(b)
        mrow.addStretch(1)
        sl.addLayout(mrow)
        body.addWidget(sel, 1)

        # ---------- device ----------
        self.portbar = PortBar(["mc6pro", "morningstar"])
        self.portbar.read_btn.setText("Read names from MC6 Pro")
        self.portbar.read_btn.setToolTip("Reads the bank and switch names of the bank showing "
                                         "on the pedal. Messages can't be read back.")
        self.portbar.send_btn.setText("Write bank to MC6 Pro")
        self.portbar.read_clicked.connect(self.read_device)
        self.portbar.send_clicked.connect(self.write_device)
        root.addWidget(self.portbar)
        self.status = QLabel(objectName="hint", wordWrap=True)
        root.addWidget(self.status)

        self.refresh()
        self.select(0)

    # ------------------------------------------------------------ display
    def set_bank(self, bank: mc.Bank):
        self.bank = bank
        self.refresh()
        self.select(min(self.current, mc.N_PRESETS - 1))

    def refresh(self):
        self._loading = True
        self.bank_name.setText(self.bank.name)
        for i, t in enumerate(self.tiles):
            idx = self.page * 6 + i
            t.show_switch(idx, self.bank.switches[idx])
        if self.bank.name.strip().upper() == "OUROBOROS LOOPER":
            self.page_hint.setText(f"Page {self.page + 1}: "
                                   f"{mc.OUROBOROS_PAGE_NAMES[self.page]}. Ouroboros lights these "
                                   "switches itself while it runs.")
        else:
            self.page_hint.setText("Top row D E F, bottom row A B C, as on the pedal. "
                                   "Click a switch to edit it.")
        self._loading = False

    def _set_page(self, p):
        self.page = p
        self.refresh()
        self.select(p * 6 + (self.current % 6))

    def select(self, idx: int):
        self.current = idx
        if idx // 6 != self.page:
            self.page = idx // 6
            self.page_group.button(self.page).setChecked(True)
            self.refresh()
        self.tiles[idx % 6].setChecked(True)
        s = self.bank.switches[idx]
        self._loading = True
        self.title.setText(f"<b>Switch {mc.letter(idx)}</b> (page {idx // 6 + 1})")
        self.short.setText(s.short)
        self.toggle_name.setText(s.toggle_name)
        self.long.setText(s.long)
        _pick(self.led, s.led)
        _pick(self.text_c, s.text)
        _pick(self.bg, s.background)
        self.toggle.setChecked(s.toggle)
        self.blink.setChecked(s.blink)
        _pick(self.bitwig, s.bitwig)
        self.ob_press.setCurrentIndex(0)
        self.ob_hold.setCurrentIndex(0)
        self._fill_table(s)
        self._loading = False

    def _fill_table(self, s: mc.Switch):
        self.table.setRowCount(0)
        for m in s.messages:
            self._insert_row(m)

    def _insert_row(self, m: mc.Message):
        r = self.table.rowCount()
        self.table.insertRow(r)
        when = QComboBox()
        for k, v in WHEN.items():
            when.addItem(v, k)
        if m.action not in WHEN:
            when.addItem(mc.ACTIONS.get(m.action, "Other"), m.action)
        _pick(when, m.action)
        kind = QComboBox()
        kind.addItem("CC", "cc")
        kind.addItem("Program change", "pc")
        _pick(kind, m.kind)
        num, val, ch = QSpinBox(), QSpinBox(), QSpinBox()
        num.setRange(0, 127)
        val.setRange(0, 127)
        ch.setRange(1, 16)
        num.setValue(m.number)
        val.setValue(m.value)
        ch.setValue(m.channel)
        val.setEnabled(m.kind == "cc")
        pos = QComboBox()
        for k, v in mc.POSITIONS.items():
            pos.addItem(v, k)
        _pick(pos, m.position)
        for c, w in enumerate((when, kind, num, val, ch, pos)):
            self.table.setCellWidget(r, c, w)
            sig = w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged
            sig.connect(self._table_edited)

    def _table_messages(self) -> list[mc.Message]:
        out = []
        for r in range(self.table.rowCount()):
            w = [self.table.cellWidget(r, c) for c in range(6)]
            out.append(mc.Message(action=w[0].currentData(), kind=w[1].currentData(),
                                  number=w[2].value(), value=w[3].value(), channel=w[4].value(),
                                  position=w[5].currentData()))
            w[3].setEnabled(w[1].currentData() == "cc")
        return out

    # ------------------------------------------------------------ edits
    def _bank_name_changed(self, text):
        self.bank.name = text
        self.refresh()
        self.changed.emit()

    def _edited(self, *_):
        if self._loading:
            return
        s = self.bank.switches[self.current]
        s.short, s.toggle_name, s.long = self.short.text(), self.toggle_name.text(), self.long.text()
        s.led, s.text, s.background = self.led.currentData(), self.text_c.currentData(), \
            self.bg.currentData()
        s.toggle, s.blink = self.toggle.isChecked(), self.blink.isChecked()
        s.bitwig = self.bitwig.currentData()
        self.tiles[self.current % 6].show_switch(self.current, s)
        self.changed.emit()

    def _table_edited(self, *_):
        if self._loading:
            return
        self.bank.switches[self.current].messages = self._table_messages()
        self.changed.emit()

    def _add_msg(self):
        s = self.bank.switches[self.current]
        if len(s.messages) >= mc.N_MESSAGES:
            QMessageBox.information(self, "Full", f"A switch holds at most {mc.N_MESSAGES} messages.")
            return
        last = s.messages[-1] if s.messages else None
        m = mc.Message(channel=last.channel if last else 1,
                       number=(last.number + 1) % 128 if last else 0)
        s.messages.append(m)
        self._loading = True
        self._insert_row(m)
        self._loading = False
        self.changed.emit()

    def _remove_msg(self):
        r = self.table.currentRow()
        s = self.bank.switches[self.current]
        if r < 0 and s.messages:
            r = len(s.messages) - 1
        if 0 <= r < len(s.messages):
            del s.messages[r]
            self.select(self.current)
            self.changed.emit()

    def _apply_ouroboros(self):
        press, hold = self.ob_press.currentData(), self.ob_hold.currentData()
        if not press and not hold:
            return
        s = self.bank.switches[self.current]
        s.messages = []
        for when, key in ((mc.PRESS, press), (mc.LONG_PRESS, hold)):
            if key:
                s.messages.append(mc.Message(when, "cc", mc.ouroboros_action_cc(key), 127,
                                             mc.OUROBOROS_CHANNEL))
        if press and not s.short.strip():
            s.short = ob.BY_KEY[press].label.upper()[:mc.NAME_LEN]
        self.select(self.current)
        self.refresh()
        self.changed.emit()

    def _copy_look(self):
        src = self.bank.switches[self.current]
        for i in range(self.page * 6, self.page * 6 + 6):
            d = self.bank.switches[i]
            d.led, d.text, d.background = src.led, src.text, src.background
        self.refresh()
        self.changed.emit()

    def _replace(self, bank: mc.Bank, what: str):
        if QMessageBox.question(self, what, f"Replace all 24 switches here with the {what}? "
                                "(Nothing is sent to the pedal until you click Write.)"
                                ) != QMessageBox.Yes:
            return
        self.set_bank(bank)
        self.changed.emit()

    def _ouroboros(self):
        self._replace(mc.ouroboros_bank(), "Ouroboros layout")

    def _bitwig(self):
        self._replace(mc.bitwig_bank(), "Bitwig layout")

    def _clear(self):
        self._replace(mc.Bank(), "empty bank")

    # ------------------------------------------------------------ files
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open MC6 Pro bank", str(Path.home()),
                                              BANK_FILTER)
        if not path:
            return
        try:
            self.set_bank(mc.Bank.load(Path(path)))
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Couldn't open", str(e))
            return
        self.changed.emit()

    def save_file(self):
        name = (self.bank.name.strip() or "bank").replace("/", "-") + ".mc6bank"
        path, _ = QFileDialog.getSaveFileName(self, "Save MC6 Pro bank",
                                              str(Path.home() / name), BANK_FILTER)
        if path:
            self.bank.save(Path(path))
            self.status.setText(f"Saved {path}")

    # ------------------------------------------------------------ device
    def write_device(self):
        problems = self.bank.problems()
        if problems:
            QMessageBox.warning(self, "Fix these first", "\n".join(problems))
            return
        port = self.portbar.port(self)
        if not port:
            return
        if QMessageBox.question(
                self, "Write to MC6 Pro",
                f"This replaces the bank that is showing on the MC6 Pro with "
                f"“{self.bank.name}”: its name and all 24 switches. Other banks and the "
                "pedal's settings stay as they are.\n\n"
                "If that bank holds anything you want to keep, back it up in the Morningstar "
                "editor first. Close the editor, Ouroboros and Bitwig, so the port is free.\n\n"
                "Write now?") != QMessageBox.Yes:
            return
        msgs = mc.bank_messages(self.bank)
        msgs.append(mc.lcd_message("Ouroboros Controllers"))
        self.portbar.busy(True)
        self.status.setText(f"Writing {len(msgs)} messages to the MC6 Pro…")

        def done(_, err):
            self.portbar.busy(False)
            if err:
                self.status.setText("Write failed.")
                QMessageBox.critical(self, "Write failed", str(err))
            else:
                self.status.setText(f"“{self.bank.name}” is on the MC6 Pro. Change bank and "
                                    "come back to check that it stuck.")

        run_async(self, lambda: midi_io.send_many(port, msgs, gap_ms=10), done)

    def read_device(self):
        port = self.portbar.port(self)
        if not port:
            return
        reqs = [mc.request(mc.REQ_INFO), mc.request(mc.REQ_BANK)]
        for p in range(mc.N_PRESETS):
            reqs += [mc.request(mc.REQ_SHORT, p), mc.request(mc.REQ_TOGGLE, p),
                     mc.request(mc.REQ_LONG, p)]
        self.portbar.busy(True)
        self.status.setText("Reading names from the MC6 Pro…")

        def done(raw, err):
            self.portbar.busy(False)
            if err:
                self.status.setText("Read failed.")
                QMessageBox.critical(self, "Read failed", str(err))
                return
            self._apply_names(raw)

        run_async(self, lambda: midi_io.request_many(port, reqs, gap_ms=10), done)

    def _apply_names(self, raw: bytes):
        info, got, bank_name = None, 0, None
        replies = [r for r in (mc.parse_reply(m) for m in mc.split_sysex(raw))
                   if r and r["op2"] != 0x7F]
        # Morningstar's page says the bank-name reply may come back as op2 21 with op3 0,
        # like switch A's short name. If two such replies arrive, the first is the bank.
        a_short = [r for r in replies if r["op2"] == mc.REQ_SHORT and r["op3"] == 0]
        if len(a_short) > 1:
            bank_name = mc.reply_text(a_short[0])
            replies.remove(a_short[0])
        for r in replies:
            if r["op2"] == mc.REQ_INFO:
                try:
                    info = mc.parse_info(r)
                except ValueError:
                    pass
            elif r["op2"] == mc.REQ_BANK:
                bank_name = mc.reply_text(r)
            elif r["op2"] in (mc.REQ_SHORT, mc.REQ_TOGGLE, mc.REQ_LONG) and r["op3"] < mc.N_PRESETS:
                s = self.bank.switches[r["op3"]]
                t = mc.reply_text(r)
                if r["op2"] == mc.REQ_SHORT:
                    s.short = t
                elif r["op2"] == mc.REQ_TOGGLE:
                    s.toggle_name = t
                else:
                    s.long = t
                got += 1
        if bank_name is not None:
            self.bank.name = bank_name
        self.refresh()
        self.select(self.current)
        self.changed.emit()
        fw = f" (firmware {info['firmware']})" if info else ""
        if info and info["model"] != mc.MODEL_MC6_PRO:
            QMessageBox.warning(self, "Not an MC6 Pro",
                                f"The pedal reports model {info['model']}, not the MC6 Pro. "
                                "Names were read, but writing a bank may not work.")
        self.status.setText(f"Read {got} names from the MC6 Pro{fw}. Messages and colours "
                            "can't be read back; they are what's in this app.")
