"""Ouroboros looper maps: assign MIDImix / MPD218 controls to looper actions.

Ouroboros (https://github.com/anotherwildo/ouroboros) keeps one MIDI map: a
list of bindings, each matching a CC, note or program change on a channel and
naming an action. This module builds those bindings from the controls' current
messages, writes them as an Ouroboros map file (File → Import map… in
Ouroboros), or merges them straight into the standalone app's settings.

A binding serialises exactly as Ouroboros's serde types do:
    {"channel": 1, "cc": 19, "note": false, "program": false, "toggle": false,
     "action": {"TrackLevel": 0}}        # unit actions are plain strings
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .midimix import MidimixPreset, LED_MUTE_ROW, LED_REC_ROW
from .mpd218 import Mpd218Preset
from .paths import config_home

N_TRACKS = 6
MAP_FORMAT = "ouroboros-midi-map"
MAP_VERSION = 1


# ------------------------------------------------------------------ actions

@dataclass(frozen=True)
class Action:
    key: str            # "RecPlay:0" or "AllStartStop"
    label: str
    continuous: bool

    def to_json(self):
        name, _, track = self.key.partition(":")
        return {name: int(track)} if track else name


def _actions() -> list[Action]:
    a = []
    per_track = [("RecPlay", "Rec/Dub/Play"), ("StopClear", "Stop/Clear"), ("Stop", "Stop"),
                 ("Clear", "Clear"), ("UndoRedo", "Undo/Redo"), ("Reverse", "Reverse"),
                 ("TrackFx", "Track FX")]
    for t in range(N_TRACKS):
        for k, lbl in per_track:
            a.append(Action(f"{k}:{t}", f"{lbl} {t + 1}", False))
    for k, lbl in [("UndoRedoLast", "Undo/Redo (last)"), ("AllStartStop", "All start/stop"),
                   ("StopAll", "Stop all"), ("ClearAll", "Clear all"),
                   ("TogglePlayMode", "Multi/Single"), ("ToggleRecAction", "Rec→Dub / Rec→Play"),
                   ("Rhythm", "Rhythm start/stop"), ("CountIn", "Count-in on/off"),
                   ("TapTempo", "Tap tempo"), ("InputFx", "Input FX on/off"),
                   ("MemoryPrev", "Memory −"), ("MemoryNext", "Memory +"),
                   ("MemoryWrite", "Write memory")]:
        a.append(Action(k, lbl, False))
    for t in range(N_TRACKS):
        a.append(Action(f"TrackLevel:{t}", f"Level {t + 1}", True))
    for t in range(N_TRACKS):
        a.append(Action(f"TrackFxMix:{t}", f"FX mix {t + 1}", True))
    a += [Action("MasterLevel", "Output level", True), Action("RhythmLevel", "Rhythm level", True)]
    return a


ACTIONS = _actions()
BY_KEY = {a.key: a for a in ACTIONS}
PRESS_ACTIONS = [a for a in ACTIONS if not a.continuous]
LEVEL_ACTIONS = [a for a in ACTIONS if a.continuous]


# ------------------------------------------------------------------ controls

@dataclass(frozen=True)
class ControlRef:
    id: str          # e.g. "mm.fader.3", "mpd.pad.0.5"
    device: str      # "midimix" | "mpd218"
    name: str
    continuous: bool  # knob/fader (True) or button/pad (False)


def controls() -> list[ControlRef]:
    out = []
    for s in range(8):
        for r, rn in enumerate(["top", "middle", "bottom"]):
            out.append(ControlRef(f"mm.knob.{s}.{r}", "midimix", f"MIDImix knob {s + 1} {rn}", True))
    for i in range(9):
        out.append(ControlRef(f"mm.fader.{i}", "midimix",
                              "MIDImix master fader" if i == 8 else f"MIDImix fader {i + 1}", True))
    for row, rn in enumerate(["Mute", "Rec Arm", "Solo + Mute"]):
        for s in range(8):
            out.append(ControlRef(f"mm.button.{row}.{s}", "midimix", f"MIDImix {rn} {s + 1}", False))
    for b in range(3):
        for i in range(16):
            out.append(ControlRef(f"mpd.pad.{b}.{i}", "mpd218", f"MPD218 pad {'ABC'[b]}{i + 1}", False))
    for b in range(3):
        for i in range(6):
            out.append(ControlRef(f"mpd.dial.{b}.{i}", "mpd218", f"MPD218 knob {'ABC'[b]}{i + 1}", True))
    return out


CONTROLS = controls()
CONTROL_BY_ID = {c.id: c for c in CONTROLS}


def default_assignments() -> dict[str, str]:
    """A ready-to-play looper layout for both controllers."""
    a: dict[str, str] = {}
    # MIDImix: strips 1-6 are tracks 1-6.
    for t in range(N_TRACKS):
        a[f"mm.fader.{t}"] = f"TrackLevel:{t}"
        a[f"mm.knob.{t}.0"] = f"TrackFxMix:{t}"
        a[f"mm.button.0.{t}"] = f"RecPlay:{t}"
        a[f"mm.button.1.{t}"] = f"StopClear:{t}"
        a[f"mm.button.2.{t}"] = f"UndoRedo:{t}"
    a["mm.fader.6"] = "RhythmLevel"
    a["mm.fader.8"] = "MasterLevel"
    a["mm.button.0.6"], a["mm.button.0.7"] = "AllStartStop", "UndoRedoLast"
    a["mm.button.1.6"], a["mm.button.1.7"] = "Rhythm", "TapTempo"
    a["mm.button.2.6"], a["mm.button.2.7"] = "MemoryPrev", "MemoryNext"
    # MPD218 bank A: rows 1-2 rec/play, rows 3-4 stop/clear (pad 1 = bottom left).
    bank_a = [f"RecPlay:{t}" for t in range(4)] + ["RecPlay:4", "RecPlay:5", "AllStartStop", "UndoRedoLast"] \
        + [f"StopClear:{t}" for t in range(4)] + ["StopClear:4", "StopClear:5", "Rhythm", "TapTempo"]
    bank_b = [f"UndoRedo:{t}" for t in range(6)] + [f"TrackFx:{t}" for t in range(6)] \
        + ["MemoryPrev", "MemoryNext", "MemoryWrite", "StopAll"]
    bank_c = [f"Reverse:{t}" for t in range(6)] + [f"Stop:{t}" for t in range(6)] \
        + ["CountIn", "InputFx", "TogglePlayMode", "ToggleRecAction"]
    for b, keys in enumerate([bank_a, bank_b, bank_c]):
        for i, k in enumerate(keys):
            a[f"mpd.pad.{b}.{i}"] = k
    for t in range(N_TRACKS):
        a[f"mpd.dial.0.{t}"] = f"TrackLevel:{t}"
        a[f"mpd.dial.1.{t}"] = f"TrackFxMix:{t}"
    a["mpd.dial.2.0"], a["mpd.dial.2.1"] = "MasterLevel", "RhythmLevel"
    return a


# ------------------------------------------------------------------ messages

def message_for(cid: str, mm: MidimixPreset, mpd: Mpd218Preset):
    """(kind, channel, number, toggle) a control sends now, or (None, reason)."""
    p = cid.split(".")
    if p[0] == "mm":
        if p[1] == "knob":
            c = mm.knobs[int(p[2])][int(p[3])]
        elif p[1] == "fader":
            c = mm.faders[int(p[2])]
        else:
            c = mm.buttons[int(p[2])][int(p[3])]
        return ("note" if c.is_note else "cc", c.channel, c.number, False)
    if p[1] == "pad":
        pad = mpd.pads[int(p[2])][int(p[3])]
        toggle = pad.trigger == 1
        if pad.type == 0:
            return ("note", pad.channel, pad.note, toggle)
        return ("program", pad.channel, pad.program, False)
    d = mpd.dials[int(p[2])][int(p[3])]
    if d.type == 0:
        return ("cc", d.channel, d.cc, False)
    why = {1: "sends aftertouch", 2: "sends NRPN inc/dec", 3: "is a relative (inc/dec) knob"}
    return (None, why.get(d.type, "sends an unsupported message"))


def build(assign: dict[str, str], mm: MidimixPreset | None, mpd: Mpd218Preset | None
          ) -> tuple[list[dict], list[str]]:
    """Ouroboros bindings for every assigned control, plus warnings."""
    bindings, warnings = [], []
    seen: dict[tuple, str] = {}
    mm = mm or MidimixPreset()
    mpd = mpd or Mpd218Preset()
    for c in CONTROLS:
        key = assign.get(c.id)
        if not key:
            continue
        act = BY_KEY.get(key)
        if act is None:
            continue
        if act.continuous != c.continuous:
            warnings.append(f"{c.name}: “{act.label}” needs a "
                            f"{'knob or fader' if act.continuous else 'button or pad'}; skipped.")
            continue
        msg = message_for(c.id, mm, mpd)
        if msg[0] is None:
            warnings.append(f"{c.name} {msg[1]}; set it to CC (absolute) to use it. Skipped.")
            continue
        kind, ch, num, toggle = msg
        k = (kind, ch, num)
        if k in seen:
            warnings.append(f"{c.name} sends the same {kind} {num} on ch {ch} as {seen[k]}; "
                            "only the first one will work (Fix clashes moves it).")
            continue
        seen[k] = c.name
        bindings.append({"channel": int(ch), "cc": int(num), "note": kind == "note",
                         "program": kind == "program", "toggle": bool(toggle),
                         "action": act.to_json()})
    if any(v and k.startswith("mm.button.") for k, v in assign.items()):
        rows = [(0, LED_MUTE_ROW), (1, LED_REC_ROW)]
        unlit = [s + 1 for r, leds in rows for s in range(8)
                 if assign.get(f"mm.button.{r}.{s}")
                 and not (mm.buttons[r][s].is_note and mm.buttons[r][s].channel == 1
                          and mm.buttons[r][s].number == leds[s])]
        if unlit:
            warnings.append("Some MIDImix Mute/Rec Arm buttons don't send their factory notes, so "
                            "their lights won't follow Ouroboros (Reset to Akai factory mapping "
                            "fixes this).")
    return bindings, warnings


def map_document(assign, mm, mpd, use_midimix=True, use_mpd218=True, name=None):
    keep = {k: v for k, v in assign.items()
            if (use_midimix and k.startswith("mm.")) or (use_mpd218 and k.startswith("mpd."))}
    bindings, warnings = build(keep, mm if use_midimix else None, mpd if use_mpd218 else None)
    hints = (["MIDI Mix"] if use_midimix else []) + (["MPD218"] if use_mpd218 else [])
    doc = {
        "format": MAP_FORMAT, "version": MAP_VERSION,
        "name": name or " + ".join(h.replace("MIDI Mix", "MIDImix") for h in hints),
        "made_by": f"Ouroboros Controllers {__version__}",
        "controllers": hints,
        "bindings": bindings,
    }
    return doc, warnings


def fix_clashes(assign: dict[str, str], mm: MidimixPreset, mpd: Mpd218Preset) -> int:
    """Move MPD218 knobs whose CC clashes with a mapped MIDImix control to a free
    channel (2-16). Ouroboros can't tell controllers apart, only messages.
    Returns how many knobs moved; the MPD218 preset must be sent again."""
    used = set()
    for cid in assign:
        if cid.startswith("mm."):
            m = message_for(cid, mm, mpd)
            if m[0]:
                used.add((m[0], m[1], m[2]))
    for b, bank in enumerate(mpd.pads):
        for i, p in enumerate(bank):
            m = message_for(f"mpd.pad.{b}.{i}", mm, mpd)
            used.add((m[0], m[1], m[2]))
    moved = 0
    for b, bank in enumerate(mpd.dials):
        for d in bank:
            if d.type == 0 and ("cc", d.channel, d.cc) in used:
                for ch in range(2, 17):
                    if ("cc", ch, d.cc) not in used:
                        d.channel = ch
                        moved += 1
                        break
            if d.type == 0:
                used.add(("cc", d.channel, d.cc))
    return moved


# ------------------------------------------------------------------ install

def config_file() -> Path:
    return config_home() / "ouroboros" / "app.json"


def ouroboros_running() -> bool:
    if sys.platform == "win32":
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ouroboros.exe", "/NH"],
                           capture_output=True, text=True, errors="replace",
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return "ouroboros.exe" in r.stdout.lower()
    if not shutil.which("pgrep"):
        return False
    # the Mac app's program is "Ouroboros", with a capital
    r = subprocess.run(["pgrep", "-ix", "ouroboros"], capture_output=True)
    return r.returncode == 0


def _same_msg(a: dict, b: dict) -> bool:
    kind = lambda x: "p" if x.get("program") else ("n" if x.get("note") else "c")
    return kind(a) == kind(b) and a["cc"] == b["cc"] and a["channel"] == b["channel"]


def merge(existing: list[dict], new: list[dict], replace: bool = False) -> list[dict]:
    """New bindings win over old ones on the same message; others are kept."""
    if replace:
        return list(new)
    kept = [b for b in existing if not any(_same_msg(b, n) for n in new)]
    return kept + list(new)


def install(doc: dict, replace: bool = False, path: Path | None = None) -> Path:
    """Merge the map into the Ouroboros standalone app's settings (app.json)."""
    path = path or config_file()
    state = {}
    if path.exists():
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Couldn't read {path}: {e}") from e
        backup = path.with_suffix(".json.bak")
        shutil.copy2(path, backup)
    mapping = state.get("mapping") or {}
    existing = mapping.get("bindings")
    if existing is None:
        existing = _mc6_default_bindings()
    state["mapping"] = {"bindings": merge(existing, doc["bindings"], replace)}
    midi = state.setdefault("midi", {})
    midi["lights"] = True
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path


def _mc6_default_bindings() -> list[dict]:
    """Ouroboros's built-in MC6 Pro map (channel 16), kept when we add ours."""
    cc = {"RecPlay": 20, "StopClear": 30, "UndoRedo": 40, "TrackFx": 50, "Stop": 80,
          "Clear": 86, "Reverse": 72}
    unit = {"AllStartStop": 60, "UndoRedoLast": 61, "TogglePlayMode": 62, "Rhythm": 63,
            "CountIn": 64, "TapTempo": 65, "MemoryPrev": 66, "MemoryNext": 67,
            "MemoryWrite": 68, "ToggleRecAction": 69, "InputFx": 70, "StopAll": 71}
    out = []
    for a in ACTIONS:
        name, _, t = a.key.partition(":")
        num = cc[name] + int(t) if name in cc and t else unit.get(name)
        if num is not None:
            out.append({"channel": 16, "cc": num, "note": False, "program": False,
                        "toggle": False, "action": a.to_json()})
    return out
