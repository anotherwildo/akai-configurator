"""Akai MIDImix preset model and SysEx (.midimix) encoder/decoder.

Layout (146 bytes), worked out from .midimix files saved by Akai's MIDImix
Editor and the Bitwig scripts that depend on them:

    F0 47 00 31 67 01 0A         header: Akai, MIDImix, dump, length 138
    24 x (ch, cc)                knobs, strip by strip: strip1 top/mid/bottom, strip2 ...
    9  x (ch, cc)                faders 1-8, then master
    24 x (ch, type, number)      buttons: Mute row 1-8, Rec Arm row 1-8,
                                 then Solo layer (Solo held + Mute row) 1-8
                                 type 0 = note, 1 = CC
    F7

Channels are stored 0-15 (shown here as 1-16). The Bank Left / Bank Right /
Solo buttons are fixed (notes 25, 26, 27) and are not part of a preset.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

MANUFACTURER = 0x47
DEVICE_ID = 0x31
CMD_DUMP = 0x67          # what the editor stores in .midimix files (device -> host)
CMD_WRITE = 0x64         # host -> device "load preset" (Akai convention, as on the MPK mini)
CMD_QUERY = 0x66
PAYLOAD = 24 * 2 + 9 * 2 + 24 * 3   # 138
FILE_SIZE = 7 + PAYLOAD + 1          # 146

STRIPS = 8
KNOB_ROWS = 3
BUTTON_ROWS = ["Mute", "Rec Arm", "Solo (Solo + Mute)"]

BANK_LEFT_NOTE, BANK_RIGHT_NOTE, SOLO_NOTE = 25, 26, 27
# LED addresses are fixed in hardware whatever the preset says (note-on, channel 1).
LED_MUTE_ROW = [1, 4, 7, 10, 13, 16, 19, 22]
LED_REC_ROW = [3, 6, 9, 12, 15, 18, 21, 24]

FACTORY_KNOB_CC = [[16, 17, 18], [20, 21, 22], [24, 25, 26], [28, 29, 30],
                   [46, 47, 48], [50, 51, 52], [54, 55, 56], [58, 59, 60]]
FACTORY_FADER_CC = [19, 23, 27, 31, 49, 53, 57, 61, 62]
FACTORY_BUTTON_NOTES = [
    [1, 4, 7, 10, 13, 16, 19, 22],     # Mute
    [3, 6, 9, 12, 15, 18, 21, 24],     # Rec Arm
    [2, 5, 8, 11, 14, 17, 20, 23],     # Solo layer
]


@dataclass
class Control:
    channel: int = 1   # 1-16
    number: int = 0    # CC or note number
    is_note: bool = False

    def label(self) -> str:
        return f"{'NT' if self.is_note else 'CC'} {self.number} · ch {self.channel}"


@dataclass
class MidimixPreset:
    knobs: list[list[Control]] = field(default_factory=list)   # [strip][row]
    faders: list[Control] = field(default_factory=list)        # 8 + master
    buttons: list[list[Control]] = field(default_factory=list)  # [row][strip]

    def __post_init__(self):
        if not self.knobs:
            self.knobs = [[Control(1, FACTORY_KNOB_CC[s][r]) for r in range(KNOB_ROWS)]
                          for s in range(STRIPS)]
        if not self.faders:
            self.faders = [Control(1, cc) for cc in FACTORY_FADER_CC]
        if not self.buttons:
            self.buttons = [[Control(1, FACTORY_BUTTON_NOTES[r][s], True) for s in range(STRIPS)]
                            for r in range(3)]

    def _payload(self) -> bytes:
        out = bytearray()
        for strip in self.knobs:
            for c in strip:
                out += bytes([_ch(c.channel), _clip(c.number)])
        for c in self.faders:
            out += bytes([_ch(c.channel), _clip(c.number)])
        for row in self.buttons:
            for c in row:
                out += bytes([_ch(c.channel), 0 if c.is_note else 1, _clip(c.number)])
        assert len(out) == PAYLOAD
        return bytes(out)

    def to_file_bytes(self) -> bytes:
        """Bytes exactly as Akai's MIDImix Editor saves a .midimix file."""
        return bytes([0xF0, MANUFACTURER, 0x00, DEVICE_ID, CMD_DUMP, PAYLOAD >> 7,
                      PAYLOAD & 0x7F]) + self._payload() + b"\xF7"

    def to_write_message(self, cmd: int = CMD_WRITE) -> bytes:
        """SysEx that loads this preset into the MIDImix."""
        return bytes([0xF0, MANUFACTURER, 0x7F, DEVICE_ID, cmd, PAYLOAD >> 7,
                      PAYLOAD & 0x7F]) + self._payload() + b"\xF7"

    @staticmethod
    def query_message() -> bytes:
        return bytes([0xF0, MANUFACTURER, 0x7F, DEVICE_ID, CMD_QUERY, 0x00, 0x00, 0xF7])

    @classmethod
    def from_sysex(cls, data: bytes) -> "MidimixPreset":
        data = bytes(data)
        start = data.find(b"\xF0\x47")
        while start >= 0 and not (len(data) >= start + FILE_SIZE and data[start + 3] == DEVICE_ID
                                  and ((data[start + 5] << 7) | data[start + 6]) == PAYLOAD):
            start = data.find(b"\xF0\x47", start + 1)
        if start < 0:
            raise ValueError("No MIDImix preset found (expected F0 47 xx 31 .. 01 0A ...)")
        d = data[start + 7:start + 7 + PAYLOAD]
        if data[start + FILE_SIZE - 1] != 0xF7:
            raise ValueError("MIDImix preset is truncated")
        p = cls.__new__(cls)
        o = 0
        p.knobs = []
        for _ in range(STRIPS):
            strip = []
            for _ in range(KNOB_ROWS):
                strip.append(Control(d[o] + 1, d[o + 1]))
                o += 2
            p.knobs.append(strip)
        p.faders = []
        for _ in range(9):
            p.faders.append(Control(d[o] + 1, d[o + 1]))
            o += 2
        p.buttons = []
        for _ in range(3):
            row = []
            for _ in range(STRIPS):
                row.append(Control(d[o] + 1, d[o + 2], d[o + 1] == 0))
                o += 3
            p.buttons.append(row)
        return p

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "MidimixPreset":
        p = cls.__new__(cls)
        p.knobs = [[Control(**c) for c in s] for s in d["knobs"]]
        p.faders = [Control(**c) for c in d["faders"]]
        p.buttons = [[Control(**c) for c in r] for r in d["buttons"]]
        return p

    def conflicts(self) -> list[str]:
        """Controls that send the same message (DAWs can't tell them apart)."""
        seen: dict[tuple, str] = {}
        out = []
        items = []
        for s, strip in enumerate(self.knobs):
            for r, c in enumerate(strip):
                items.append((f"Knob {s + 1}.{r + 1}", c))
        for i, c in enumerate(self.faders):
            items.append(("Master fader" if i == 8 else f"Fader {i + 1}", c))
        for r, row in enumerate(self.buttons):
            for s, c in enumerate(row):
                items.append((f"{BUTTON_ROWS[r]} {s + 1}", c))
        for name, c in items:
            key = (c.channel, c.is_note, c.number)
            if key in seen:
                out.append(f"{name} duplicates {seen[key]} ({c.label()})")
            else:
                seen[key] = name
        for fixed, n in (("Bank Left", BANK_LEFT_NOTE), ("Bank Right", BANK_RIGHT_NOTE),
                         ("Solo", SOLO_NOTE)):
            key = (1, True, n)
            if key in seen:
                out.append(f"{seen[key]} uses note {n} on ch 1, same as the fixed {fixed} button")
        return out


def _ch(ch: int) -> int:
    return max(0, min(15, int(ch) - 1))


def _clip(v: int) -> int:
    return max(0, min(127, int(v)))
