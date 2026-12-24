"""Ouroboros tab: choose a looper action for each MIDImix / MPD218 control."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QHeaderView,
                               QCheckBox, QFileDialog, QMessageBox, QPlainTextEdit, QButtonGroup,
                               QRadioButton, QSplitter, QAbstractItemView)

from .. import ouroboros as ob
from .common import note_name


class OuroborosTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.assign: dict[str, str] = ob.default_assignments()
        self._loading = False

        root = QVBoxLayout(self)
        intro = QLabel(
            "Play the <b>Ouroboros</b> looper from these controllers. Pick what each control does, "
            "then <b>Export map file</b> and use <i>Import map…</i> under <i>MC6 Pro &amp; MIDI</i> "
            "in Ouroboros (app or plugin). Or, with the Ouroboros app closed, click "
            "<b>Add to Ouroboros now</b>. Send the presets to the hardware first, so the "
            "controllers send what the map expects.")
        intro.setWordWrap(True)
        root.addWidget(intro)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Show:"))
        self.show_group = QButtonGroup(self)
        for i, name in enumerate(["MIDImix", "MPD218"]):
            rb = QRadioButton(name)
            rb.setChecked(i == 0)
            self.show_group.addButton(rb, i)
            bar.addWidget(rb)
        self.show_group.idClicked.connect(lambda _: self.refresh())
        bar.addSpacing(20)
        b = QPushButton("Looper layout")
        b.setToolTip("Strips/pads 1-6 = tracks 1-6: rec/play, stop, undo, levels and FX mix")
        b.clicked.connect(self._default)
        bar.addWidget(b)
        b = QPushButton("Clear this controller")
        b.clicked.connect(self._clear)
        bar.addWidget(b)
        self.fix_btn = QPushButton("Fix clashes")
        self.fix_btn.setToolTip("Move MPD218 knobs that send the same CC as a MIDImix control "
                                "to another MIDI channel")
        self.fix_btn.clicked.connect(self._fix)
        bar.addWidget(self.fix_btn)
        bar.addStretch(1)
        root.addLayout(bar)

        split = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Control", "Sends now", "Ouroboros action"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        split.addWidget(self.table)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        split.addWidget(self.log)
        split.setSizes([520, 140])
        root.addWidget(split, 1)

        bottom = QHBoxLayout()
        self.inc_mm = QCheckBox("Include MIDImix")
        self.inc_mm.setChecked(True)
        self.inc_mpd = QCheckBox("Include MPD218")
        self.inc_mpd.setChecked(True)
        self.replace = QCheckBox("Replace Ouroboros's whole map (drops its MC6 Pro switches)")
        for w in (self.inc_mm, self.inc_mpd, self.replace):
            bottom.addWidget(w)
        self.inc_mm.toggled.connect(lambda _: (self._check(), self.win.schedule_save()))
        self.inc_mpd.toggled.connect(lambda _: (self._check(), self.win.schedule_save()))
        bottom.addStretch(1)
        b = QPushButton("Export map file…")
        b.clicked.connect(self.export)
        bottom.addWidget(b)
        b = QPushButton("Add to Ouroboros now")
        b.setObjectName("primary")
        b.clicked.connect(self.install)
        bottom.addWidget(b)
        root.addLayout(bottom)
        self.refresh()

    # ---------- table ----------
    def showEvent(self, ev):
        self.refresh()
        super().showEvent(ev)

    def _device(self) -> str:
        return "midimix" if self.show_group.checkedId() == 0 else "mpd218"

    def refresh(self):
        self._loading = True
        rows = [c for c in ob.CONTROLS if c.device == self._device()]
        self.table.setRowCount(len(rows))
        mm, mpd = self.win.midimix.preset, self.win.mpd218.preset
        for r, c in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(c.name.split(" ", 1)[1]))
            msg = ob.message_for(c.id, mm, mpd)
            if msg[0] is None:
                text = f"— ({msg[1]})"
            else:
                kind, ch, num, toggle = msg
                text = {"cc": f"CC {num}", "note": f"Note {num} ({note_name(num)})",
                        "program": f"Program {num + 1}"}[kind] + f" · ch {ch or 'common'}"
                if toggle:
                    text += " · toggle"
            self.table.setItem(r, 1, QTableWidgetItem(text))
            combo = QComboBox()
            combo.addItem("— nothing —", "")
            for a in (ob.LEVEL_ACTIONS if c.continuous else ob.PRESS_ACTIONS):
                combo.addItem(a.label, a.key)
            i = combo.findData(self.assign.get(c.id, ""))
            combo.setCurrentIndex(max(0, i))
            combo.currentIndexChanged.connect(
                lambda _=0, cid=c.id, cb=combo: self._set(cid, cb.currentData()))
            self.table.setCellWidget(r, 2, combo)
        self._loading = False
        self._check()

    def _set(self, cid, key):
        if self._loading:
            return
        if key:
            self.assign[cid] = key
        else:
            self.assign.pop(cid, None)
        self._check()
        self.win.schedule_save()

    def _default(self):
        prefix = "mm." if self._device() == "midimix" else "mpd."
        self.assign = {k: v for k, v in self.assign.items() if not k.startswith(prefix)}
        self.assign.update({k: v for k, v in ob.default_assignments().items() if k.startswith(prefix)})
        self.refresh()
        self.win.schedule_save()

    def _clear(self):
        prefix = "mm." if self._device() == "midimix" else "mpd."
        self.assign = {k: v for k, v in self.assign.items() if not k.startswith(prefix)}
        self.refresh()
        self.win.schedule_save()

    def _fix(self):
        moved = ob.fix_clashes(self.assign, self.win.midimix.preset, self.win.mpd218.preset)
        self.win.mpd218.set_preset(self.win.mpd218.preset)
        self.win.schedule_save()
        self.refresh()
        if moved:
            QMessageBox.information(
                self, "Clashes fixed",
                f"Moved {moved} MPD218 knob(s) to another MIDI channel. Send the MPD218 preset "
                "to the unit again (MPD218 tab → Send to device) so it matches.")

    def _doc(self):
        return ob.map_document(self.assign, self.win.midimix.preset, self.win.mpd218.preset,
                               self.inc_mm.isChecked(), self.inc_mpd.isChecked())

    def _check(self):
        doc, warnings = self._doc()
        text = f"{len(doc['bindings'])} controls mapped."
        self.fix_btn.setVisible(any("same cc" in w for w in warnings))
        if warnings:
            text += "\n" + "\n".join(f"⚠ {w}" for w in warnings)
        self.log.setPlainText(text)

    # ---------- output ----------
    def export(self):
        doc, warnings = self._doc()
        if not doc["bindings"]:
            QMessageBox.warning(self, "Nothing to export", "No controls have an Ouroboros action.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Ouroboros map", str(Path.home() / "akai-ouroboros-map.json"),
            "Ouroboros map (*.json)")
        if not path:
            return
        doc["replace"] = self.replace.isChecked()
        Path(path).write_text(json.dumps(doc, indent=2), encoding="utf-8")
        self.log.setPlainText(
            f"Saved {path}\n\nIn Ouroboros: MC6 Pro & MIDI → Import map… and pick this file. "
            "It also ticks the controllers under MIDI controllers if they're plugged in."
            + ("\n\n" + "\n".join(f"⚠ {w}" for w in warnings) if warnings else ""))

    def install(self):
        doc, warnings = self._doc()
        if not doc["bindings"]:
            QMessageBox.warning(self, "Nothing to add", "No controls have an Ouroboros action.")
            return
        if ob.ouroboros_running():
            QMessageBox.warning(self, "Close Ouroboros first",
                                "The Ouroboros app is running and would overwrite the map when it "
                                "saves. Close it and try again, or use Export map file… and "
                                "Import map… inside Ouroboros instead.")
            return
        had = ob.config_file().exists()
        try:
            path = ob.install(doc, self.replace.isChecked())
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Couldn't update Ouroboros", str(e))
            return
        self.log.setPlainText(
            f"Added {len(doc['bindings'])} controls to {path}"
            + (f" (old settings backed up as {path.name}.bak)" if had else "") + ".\n\nStart Ouroboros, open MC6 Pro & MIDI, and tick the MIDImix and "
            "MPD218 under MIDI controllers. Turn on “Light their buttons” for the MIDImix lights.\n"
            "The Ouroboros plugin keeps its own map in each DAW project: use Import map… there."
            + ("\n\n" + "\n".join(f"⚠ {w}" for w in warnings) if warnings else ""))

    # ---------- session ----------
    def state(self) -> dict:
        return {"assign": self.assign, "midimix": self.inc_mm.isChecked(),
                "mpd218": self.inc_mpd.isChecked()}

    def set_state(self, s: dict):
        if "assign" in s:
            self.assign = {k: v for k, v in s["assign"].items() if k in ob.CONTROL_BY_ID}
        self.inc_mm.setChecked(s.get("midimix", True))
        self.inc_mpd.setChecked(s.get("mpd218", True))
        self.refresh()
