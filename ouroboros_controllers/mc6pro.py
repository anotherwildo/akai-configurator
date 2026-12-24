"""Morningstar MC6 Pro: banks, colours and the SysEx that writes them to the pedal.

Uses Morningstar's published "SysEx Documentation for External Applications".
That protocol can write a preset's names, its CC / PC messages, toggle, blink and
colours, and the bank name. It can read back only names and controller info,
not messages, so banks are kept as files on this computer.

Every message has this shape (indices from 0):

    F0 00 21 24 <model> 00 70 <op2> <op3> <op4> <op5> <op6> <op7> <txn> 00 00
    <payload ...> <checksum> F7

The checksum is the XOR of every byte before it, ANDed with 0x7F. A save flag of
0x7F stores the change in the bank; anything else is temporary.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

from . import __version__

MODEL_MC6_PRO = 0x06
N_PRESETS = 24          # four pages of six switches: A-F, G-L, M-R, S-X
PER_PAGE = 6
N_MESSAGES = 16         # message slots per preset
NAME_LEN = 32           # MC6 Pro short, toggle, long and bank names
LCD_LEN = 20

SAVE = 0x7F
TEMP = 0x00
IGNORE = 0x7E           # "other = ignore" for the on/off fields of "other data"

BANK_FORMAT = "ouroboros-controllers-mc6pro-bank"
BANK_VERSION = 1

# Action types
ACTIONS = {
    0x01: "Press", 0x02: "Release", 0x03: "Long press", 0x04: "Long press release",
    0x05: "Double tap", 0x06: "Double tap release", 0x07: "Double tap long",
    0x08: "Double tap long release", 0x09: "Release all", 0x0A: "Long press scroll",
    0x0B: "On disengage", 0x0C: "On first engage",
}
PRESS = 0x01
LONG_PRESS = 0x03

# Toggle positions a message fires in
POSITIONS = {0x00: "Position 1", 0x01: "Position 2", 0x02: "Both positions", 0x03: "Shift"}
BOTH = 0x02

MSG_NONE, MSG_PC, MSG_CC = 0x00, 0x01, 0x02


# ------------------------------------------------------------------ colours

@dataclass(frozen=True)
class Colour:
    index: int      # the "solid" value sent for LEDs and text
    name: str
    dim: int        # Morningstar's dim value, used for screen backgrounds
    rgb: str        # how the app draws it


# Index, name and dim value from Morningstar's colour chart; rgb is the matching
# CSS colour so the picture in the app looks like the pedal.
COLOURS = [Colour(*c) for c in [
    (0, "Indian Red", 119, "#cd5c5c"), (1, "Salmon", 120, "#fa8072"),
    (2, "Red", 71, "#ff0000"), (3, "Fire Brick", 121, "#b22222"),
    (4, "Dark Red", 122, "#8b0000"), (5, "Light Pink", 123, "#ffb6c1"),
    (6, "Hot Pink", 124, "#ff69b4"), (7, "Dark Pink", 73, "#e7298a"),
    (8, "Pale Violet Red", 125, "#db7093"), (9, "Light Salmon", 115, "#ffa07a"),
    (10, "Tomato", 116, "#ff6347"), (11, "Orange Red", 117, "#ff4500"),
    (12, "Dark Orange", 118, "#ff8c00"), (13, "Orange", 70, "#ffa500"),
    (14, "Gold", 111, "#ffd700"), (15, "Yellow", 66, "#ffff00"),
    (16, "Light Yellow", 114, "#ffffe0"), (17, "Khaki", 112, "#f0e68c"),
    (18, "Dark Khaki", 113, "#bdb76b"), (19, "Lavender", 102, "#e6e6fa"),
    (20, "Thistle", 109, "#d8bfd8"), (21, "Pink", 67, "#ffc0cb"),
    (22, "Rebecca Purple", 110, "#663399"), (23, "Blue Violet", 108, "#8a2be2"),
    (24, "Purple", 65, "#a020f0"), (25, "Indigo", 107, "#4b0082"),
    (26, "Pale Purple", 75, "#c8a2c8"), (27, "Green", 63, "#00ff00"),
    (28, "Forest Green", 105, "#228b22"), (29, "Dark Green", 76, "#006400"),
    (30, "Pale Green", 74, "#98fb98"), (31, "Olive", 106, "#808000"),
    (32, "Dark Sea Green", 104, "#8fbc8f"), (33, "Teal", 103, "#008080"),
    (34, "Blue", 64, "#0000ff"), (35, "Aqua", 93, "#00ffff"),
    (36, "Turquoise", 94, "#40e0d0"), (37, "Cadet Blue", 95, "#5f9ea0"),
    (38, "Steel Blue", 96, "#4682b4"), (39, "Light Steel Blue", 97, "#b0c4de"),
    (40, "Light Blue", 72, "#add8e6"), (41, "Cornsilk", 100, "#fff8dc"),
    (42, "Tan", 98, "#d2b48c"), (43, "Brown", 99, "#a52a2a"),
    (44, "Maroon", 101, "#800000"), (45, "Light Gray", 127, "#d3d3d3"),
    (46, "Gray", 68, "#808080"), (47, "Slate Gray", 126, "#708090"),
    (48, "White", 69, "#ffffff"), (49, "Black", 49, "#000000"),
]]
COLOUR = {c.index: c for c in COLOURS}
BLACK, WHITE = 49, 48


def colour_index(name: str) -> int:
    for c in COLOURS:
        if c.name.lower() == name.lower():
            return c.index
    raise KeyError(name)


def dim(index: int) -> int:
    return COLOUR.get(index, COLOUR[BLACK]).dim


# ------------------------------------------------------------------ bank model

@dataclass
class Message:
    action: int = PRESS         # see ACTIONS
    kind: str = "cc"            # "cc" or "pc"
    number: int = 0             # CC or program number
    value: int = 127            # CC value (ignored for PC)
    channel: int = 1            # 1-16
    position: int = BOTH        # see POSITIONS

    def describe(self) -> str:
        what = (f"CC {self.number} = {self.value}" if self.kind == "cc"
                else f"PC {self.number}")
        return f"{ACTIONS.get(self.action, '?')}: {what}, ch {self.channel}"


@dataclass
class Switch:
    short: str = ""
    toggle_name: str = ""
    long: str = ""
    messages: list[Message] = field(default_factory=list)
    led: int = BLACK
    text: int = WHITE
    background: int = BLACK     # drawn with the colour's dim value
    toggle: bool = False
    blink: bool = False
    bitwig: str = ""            # Bitwig action for the exported script (see bitwig.MC6_ACTIONS)


def letter(i: int) -> str:
    return chr(ord("A") + i)


@dataclass
class Bank:
    name: str = "NEW BANK"
    switches: list[Switch] = field(default_factory=lambda: [Switch() for _ in range(N_PRESETS)])

    # -------- files
    def to_dict(self) -> dict:
        return {"format": BANK_FORMAT, "version": BANK_VERSION,
                "made_by": f"Ouroboros Controllers {__version__}",
                "name": self.name, "switches": [asdict(s) for s in self.switches]}

    @classmethod
    def from_dict(cls, d: dict) -> "Bank":
        if d.get("format") not in (None, BANK_FORMAT):
            raise ValueError("This isn't an MC6 Pro bank file.")
        sw = []
        for s in d.get("switches", [])[:N_PRESETS]:
            s = dict(s)
            s["messages"] = [Message(**m) for m in s.get("messages", [])][:N_MESSAGES]
            sw.append(Switch(**{k: v for k, v in s.items() if k in Switch.__dataclass_fields__}))
        sw += [Switch() for _ in range(N_PRESETS - len(sw))]
        return cls(name=d.get("name", "BANK"), switches=sw)

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Bank":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def problems(self) -> list[str]:
        out = []
        for i, s in enumerate(self.switches):
            for m in s.messages:
                if not 1 <= m.channel <= 16:
                    out.append(f"{letter(i)}: channel {m.channel} must be 1-16.")
                if not 0 <= m.number <= 127 or not 0 <= m.value <= 127:
                    out.append(f"{letter(i)}: numbers and values must be 0-127.")
            if len(s.messages) > N_MESSAGES:
                out.append(f"{letter(i)}: at most {N_MESSAGES} messages.")
        return out


# ------------------------------------------------------------------ SysEx

def checksum(msg: bytes | list[int]) -> int:
    cs = 0
    for b in msg:
        cs ^= b
    return cs & 0x7F


def sysex(op2: int, ops=(0, 0, 0, 0, 0), payload=b"", model: int = MODEL_MC6_PRO,
          txn: int = 0) -> bytes:
    m = [0xF0, 0x00, 0x21, 0x24, model, 0x00, 0x70, op2, *ops, txn & 0x7F, 0x00, 0x00]
    m += [b & 0x7F for b in payload]
    m.append(checksum(m))
    m.append(0xF7)
    return bytes(m)


def text(s: str, length: int = NAME_LEN) -> bytes:
    raw = bytes(ch for ch in s.encode("ascii", "replace") if 0x20 <= ch < 0x7F)[:length]
    return raw.ljust(length, b" ")


def bank_name_message(name: str) -> bytes:
    # The documented "update bank name" has no save flag; it always goes to the bank.
    return sysex(0x10, payload=text(name))


def name_messages(p: int, s: Switch, save: int = SAVE) -> list[bytes]:
    return [sysex(0x01, (p, save, 0, 0, 0), text(s.short)),
            sysex(0x02, (p, save, 0, 0, 0), text(s.toggle_name)),
            sysex(0x03, (p, save, 0, 0, 0), text(s.long))]


def message_message(p: int, slot: int, m: Message | None, save: int = SAVE) -> bytes:
    if m is None:
        return sysex(0x04, (p, slot, MSG_NONE, save, 0), bytes(5))
    ch = max(1, min(16, m.channel)) - 1
    if m.kind == "pc":
        return sysex(0x04, (p, slot, MSG_PC, save, 0), bytes([m.action, m.position, m.number, ch]))
    return sysex(0x04, (p, slot, MSG_CC, save, 0),
                 bytes([m.action, m.position, m.number, m.value, ch]))


def other_data_message(p: int, s: Switch, save: int = SAVE, toggle=None, blink=None,
                       led=None) -> bytes:
    flag = lambda v: IGNORE if v is None else (0x7F if v else 0x00)
    led = s.led if led is None else led
    bg = dim(s.background)
    payload = bytes([flag(s.toggle if toggle is None else toggle),
                     flag(s.blink if blink is None else blink), IGNORE, IGNORE,
                     led, led, led, s.text, s.text, s.text, bg, bg, bg])
    return sysex(0x05, (p, 0, 0, save, 0), payload)


def switch_messages(p: int, s: Switch) -> list[bytes]:
    out = name_messages(p, s)
    for slot in range(N_MESSAGES):
        out.append(message_message(p, slot, s.messages[slot] if slot < len(s.messages) else None))
    out.append(other_data_message(p, s))
    return out


def bank_messages(bank: Bank) -> list[bytes]:
    """Everything that writes `bank` into the MC6 Pro's current bank, in order."""
    out = [bank_name_message(bank.name)]
    for p, s in enumerate(bank.switches):
        out += switch_messages(p, s)
    return out


def lcd_message(msg: str, tenths: int = 15) -> bytes:
    return sysex(0x11, (0, max(1, min(127, tenths)), 0, 0, 0), text(msg, LCD_LEN).rstrip())


# Requests and replies
REQ_SHORT, REQ_TOGGLE, REQ_LONG, REQ_BANK, REQ_INFO = 0x21, 0x22, 0x23, 0x30, 0x32


def request(op2: int, preset: int = 0) -> bytes:
    return sysex(op2, (preset, 0, 0, 0, 0))


def split_sysex(data: bytes) -> list[bytes]:
    out, cur = [], None
    for b in data:
        if b == 0xF0:
            cur = [b]
        elif cur is not None:
            cur.append(b)
            if b == 0xF7:
                out.append(bytes(cur))
                cur = None
    return out


def parse_reply(msg: bytes) -> dict | None:
    """A Morningstar reply as {model, op2, op3, op4, payload}, or None."""
    if len(msg) < 18 or msg[:4] != b"\xF0\x00\x21\x24" or msg[6] != 0x70:
        return None
    return {"model": msg[4], "op2": msg[7], "op3": msg[8], "op4": msg[9],
            "payload": msg[16:-2], "checksum_ok": checksum(msg[:-2]) == msg[-2]}


ACK_TEXT = {0x00: "OK", 0x01: "wrong model", 0x02: "wrong checksum", 0x03: "wrong payload size"}


def parse_info(reply: dict) -> dict:
    p = reply["payload"]
    if len(p) < 9:
        raise ValueError("Short controller-info reply")
    return {"model": p[0], "firmware": ".".join(str(x) for x in p[1:5]),
            "messages": p[5], "short": p[6], "long": p[7], "bank": p[8]}


def reply_text(reply: dict) -> str:
    n = reply["op4"] or len(reply["payload"])
    return bytes(reply["payload"][:n]).decode("ascii", "replace").rstrip()


# ------------------------------------------------------------------ layouts

OUROBOROS_CHANNEL = 16

# What Ouroboros's own "Write the looper bank" puts on each page, with names and
# colours for every switch. Ouroboros drives the lights itself while it runs;
# these colours are what the pedal shows the rest of the time.
_OB_PAGES = [
    # short, long, press CC, hold CC, led, text, background
    [(f"TRK {t + 1}", f"Track {t + 1} rec/dub/play, hold undo", 20 + t, 40 + t,
      "Red", "White", "Dark Red") for t in range(6)],
    [(f"STOP {t + 1}", f"Track {t + 1} stop, hold clear", 80 + t, 86 + t,
      "Dark Orange", "White", "Orange") for t in range(6)],
    [("ALL", "All tracks start/stop", 60, None, "Green", "White", "Dark Green"),
     ("UNDO", "Undo/redo last track", 61, None, "Blue", "White", "Blue"),
     ("RHYTHM", "Rhythm guide start/stop", 63, None, "Orange", "White", "Orange"),
     ("TAP", "Tap tempo", 65, None, "White", "Black", "Gray"),
     ("MEM -", "Previous memory", 66, None, "Light Blue", "White", "Steel Blue"),
     ("MEM +", "Next memory", 67, None, "Light Blue", "White", "Steel Blue")],
    [(f"FX {t + 1}", f"Track {t + 1} FX on/off", 50 + t, None,
      "Aqua", "White", "Teal") for t in range(6)],
]
OUROBOROS_PAGE_NAMES = ["Tracks: rec/dub/play", "Tracks: stop/clear", "Control", "Track FX"]


def ouroboros_bank(channel: int = OUROBOROS_CHANNEL) -> Bank:
    """The Ouroboros looper bank: same CCs, channel and names as Ouroboros's own,
    plus colours for every switch."""
    sw = []
    for page in _OB_PAGES:
        for short, long, press, hold, led, txt, bg in page:
            msgs = [Message(PRESS, "cc", press, 127, channel)]
            if hold is not None:
                msgs.append(Message(LONG_PRESS, "cc", hold, 127, channel))
            sw.append(Switch(short=short, long=long, messages=msgs, led=colour_index(led),
                             text=colour_index(txt), background=colour_index(bg)))
    return Bank(name="OUROBOROS LOOPER", switches=sw)


BITWIG_CHANNEL = 15

# A bank for playing Bitwig Studio: transport, tracks, scenes. Each switch sends a
# CC on channel 15 and the exported Bitwig script turns it into the action.
_BW_PAGES = [
    [("PLAY", "Play / pause", "play", "Green", "Dark Green"),
     ("STOP", "Stop", "stop", "White", "Gray"),
     ("REC", "Record", "record", "Red", "Dark Red"),
     ("OVERDUB", "Arranger overdub", "overdub", "Orange", "Dark Orange"),
     ("METRO", "Metronome on/off", "metronome", "Yellow", "Olive"),
     ("TAP", "Tap tempo", "tap", "White", "Gray")],
    [("UNDO", "Undo", "undo", "Blue", "Blue"),
     ("REDO", "Redo", "redo", "Blue", "Blue"),
     ("TRK -", "Select previous track", "track_prev", "Light Blue", "Steel Blue"),
     ("TRK +", "Select next track", "track_next", "Light Blue", "Steel Blue"),
     ("ARM", "Arm selected track", "arm", "Red", "Dark Red"),
     ("MUTE", "Mute selected track", "mute", "Orange", "Dark Orange")],
    [(f"SCENE {i + 1}", f"Launch scene {i + 1}", f"scene{i + 1}", "Purple", "Indigo")
     for i in range(6)],
    [("SCN -", "Scroll scenes back", "scene_prev", "Pale Purple", "Rebecca Purple"),
     ("SCN +", "Scroll scenes forward", "scene_next", "Pale Purple", "Rebecca Purple"),
     ("LOOP", "Arranger loop on/off", "loop", "Aqua", "Teal"),
     ("STOP CLIP", "Stop selected track's clips", "track_stop", "Salmon", "Fire Brick"),
     ("SOLO", "Solo selected track", "solo", "Yellow", "Olive"),
     ("USER", "Map in Bitwig by hand", "user", "Gray", "Slate Gray")],
]


def bitwig_bank(channel: int = BITWIG_CHANNEL) -> Bank:
    sw, cc = [], 20
    for page in _BW_PAGES:
        for short, long, action, led, bg in page:
            sw.append(Switch(short=short, long=long, bitwig=action,
                             messages=[Message(PRESS, "cc", cc, 127, channel)],
                             led=colour_index(led), text=WHITE, background=colour_index(bg)))
            cc += 1
    return Bank(name="BITWIG STUDIO", switches=sw)


def ouroboros_action_cc(key: str) -> int | None:
    """Ouroboros's default CC for an action key such as "RecPlay:0" (see ouroboros.py)."""
    per_track = {"RecPlay": 20, "StopClear": 30, "UndoRedo": 40, "TrackFx": 50, "Stop": 80,
                 "Clear": 86, "Reverse": 72}
    unit = {"AllStartStop": 60, "UndoRedoLast": 61, "TogglePlayMode": 62, "Rhythm": 63,
            "CountIn": 64, "TapTempo": 65, "MemoryPrev": 66, "MemoryNext": 67,
            "MemoryWrite": 68, "ToggleRecAction": 69, "InputFx": 70, "StopAll": 71}
    name, _, t = key.partition(":")
    if name in per_track and t:
        return per_track[name] + int(t)
    return unit.get(name)
