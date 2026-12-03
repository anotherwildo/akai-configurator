"""Akai MPD218 preset model and SysEx (.mpd218) encoder/decoder.

File / SysEx layout (549 bytes), as documented by the mpd-utils project
(https://github.com/mungewell/mpd-utils) and checked against Akai's factory
presets:

    F0 47 00 34 10 04 1D          header: Akai, MPD218, "program dump", length 541
    pp                            preset slot 1-16
    8 x ASCII                     name, padded with spaces
    th tl                         tempo, 7-bit split (th << 7 | tl)
    dd                            note-repeat division 0-7
    ss                            swing 50-62
    48 x 8 bytes                  pads  (3 banks x 16 pads)
    18 x 8 bytes                  dials (3 banks x 6 dials)
    F7

The same message is what the unit replies with when asked for a preset, so
.mpd218 files from Akai's own Windows/Mac editor load here unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

PADS = 16
PAD_BANKS = 3
DIALS = 6
DIAL_BANKS = 3

MANUFACTURER = 0x47
DEVICE_ID = 0x34
CMD_DUMP = 0x10
CMD_QUERY = 0x12
FILE_SIZE = 549
HEADER = bytes([0xF0, MANUFACTURER, 0x00, DEVICE_ID, CMD_DUMP, 0x04, 0x1D])

PAD_TYPES = ["Note", "Program Change", "Bank + Program"]
TRIGGERS = ["Momentary", "Toggle"]
AFTERTOUCH = ["Off", "Channel", "Poly"]
DIAL_TYPES = ["CC (absolute)", "Aftertouch", "Inc/Dec 1 (NRPN)", "Inc/Dec 2 (relative CC)"]
DIVISIONS = ["1/4", "1/4T", "1/8", "1/8T", "1/16", "1/16T", "1/32", "1/32T"]
SWINGS = [50, 54, 56, 58, 60, 62]

# Factory "MPC Pads" bank layout (bottom-left pad = pad 1).
MPC_NOTES = [37, 36, 42, 82, 40, 38, 46, 44, 48, 47, 45, 43, 49, 55, 51, 53]


@dataclass
class Pad:
    type: int = 0          # 0 Note, 1 Program Change, 2 Bank + Program
    channel: int = 10      # 1-16 (0 = device "common" channel)
    note: int = 36
    trigger: int = 0       # 0 momentary, 1 toggle
    aftertouch: int = 1    # 0 off, 1 channel, 2 poly
    program: int = 0
    msb: int = 0
    lsb: int = 0

    def to_bytes(self) -> bytes:
        return bytes(_clip(v) for v in (self.type, self.channel, self.note, self.trigger,
                                        self.aftertouch, self.program, self.msb, self.lsb))

    @classmethod
    def from_bytes(cls, b: bytes) -> "Pad":
        return cls(*b[:8])


@dataclass
class Dial:
    type: int = 0          # 0 CC, 1 aftertouch, 2 inc/dec NRPN, 3 inc/dec relative CC
    channel: int = 1
    cc: int = 3
    min: int = 0
    max: int = 127
    msb: int = 0           # NRPN MSB (Inc/Dec 1)
    lsb: int = 0           # NRPN LSB (Inc/Dec 1)
    value: int = 0         # NRPN data value (Inc/Dec 1)

    def to_bytes(self) -> bytes:
        return bytes(_clip(v) for v in (self.type, self.channel, self.cc, self.min,
                                        self.max, self.msb, self.lsb, self.value))

    @classmethod
    def from_bytes(cls, b: bytes) -> "Dial":
        return cls(*b[:8])


@dataclass
class Mpd218Preset:
    slot: int = 1
    name: str = "Linux"
    tempo: int = 120
    division: int = 4
    swing: int = 50
    pads: list[list[Pad]] = field(default_factory=list)    # [bank][pad]
    dials: list[list[Dial]] = field(default_factory=list)  # [bank][dial]

    def __post_init__(self):
        if not self.pads:
            self.pads = [[Pad(note=36 + b * 16 + i) for i in range(PADS)] for b in range(PAD_BANKS)]
        if not self.dials:
            self.dials = [[Dial(cc=FACTORY_DIAL_CC[b][i]) for i in range(DIALS)]
                          for b in range(DIAL_BANKS)]

    # ---------- encoding ----------
    def to_sysex(self, slot: int | None = None) -> bytes:
        slot = self.slot if slot is None else slot
        if not 1 <= slot <= 16:
            raise ValueError("Preset slot must be 1-16")
        name = self.name.encode("ascii", "replace")[:8].ljust(8, b" ")
        name = bytes(c if 0x20 <= c < 0x7F else 0x20 for c in name)
        tempo = max(30, min(300, int(self.tempo)))
        out = bytearray(HEADER)
        out.append(slot)
        out += name
        out += bytes([(tempo >> 7) & 0x7F, tempo & 0x7F, _clip(self.division), _clip(self.swing)])
        for bank in self.pads:
            for pad in bank:
                out += pad.to_bytes()
        for bank in self.dials:
            for dial in bank:
                out += dial.to_bytes()
        out.append(0xF7)
        assert len(out) == FILE_SIZE, len(out)
        return bytes(out)

    @classmethod
    def from_sysex(cls, data: bytes) -> "Mpd218Preset":
        data = bytes(data)
        start = data.find(b"\xF0\x47")
        while start >= 0 and not (len(data) >= start + FILE_SIZE and
                                  data[start + 3] == DEVICE_ID and data[start + 4] == CMD_DUMP):
            start = data.find(b"\xF0\x47", start + 1)
        if start < 0:
            raise ValueError("No MPD218 preset dump found (expected F0 47 xx 34 10 ...)")
        d = data[start:start + FILE_SIZE]
        if d[-1] != 0xF7:
            raise ValueError("Preset dump is truncated or not an MPD218 preset")
        p = cls.__new__(cls)
        p.slot = d[7]
        p.name = d[8:16].decode("ascii", "replace").rstrip(" \x00")
        p.tempo = (d[16] << 7) | d[17]
        p.division = d[18]
        p.swing = d[19]
        o = 20
        p.pads = []
        for _ in range(PAD_BANKS):
            p.pads.append([Pad.from_bytes(d[o + i * 8:o + i * 8 + 8]) for i in range(PADS)])
            o += PADS * 8
        p.dials = []
        for _ in range(DIAL_BANKS):
            p.dials.append([Dial.from_bytes(d[o + i * 8:o + i * 8 + 8]) for i in range(DIALS)])
            o += DIALS * 8
        return p

    @staticmethod
    def query_message(slot: int) -> bytes:
        """SysEx asking the unit to send back preset `slot` (1-16)."""
        return bytes([0xF0, MANUFACTURER, 0x7F, DEVICE_ID, CMD_QUERY, 0x00, 0x01, slot, 0xF7])

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Mpd218Preset":
        p = cls(slot=d["slot"], name=d["name"], tempo=d["tempo"], division=d["division"],
                swing=d["swing"])
        p.pads = [[Pad(**x) for x in bank] for bank in d["pads"]]
        p.dials = [[Dial(**x) for x in bank] for bank in d["dials"]]
        return p


# Akai factory dial CCs (bank A matches the factory presets; B/C continue upward).
FACTORY_DIAL_CC = [[3, 9, 12, 13, 14, 15], [16, 17, 18, 19, 20, 21], [22, 23, 24, 25, 26, 27]]


def _clip(v: int) -> int:
    return max(0, min(127, int(v)))
