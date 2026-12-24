"""Talk to the controllers on macOS and Windows, through RtMidi (Linux uses ALSA's
`amidi`, in midi_io.py, which hands over to this module elsewhere)."""
from __future__ import annotations

import queue
import re
import sys
import time


def port_names(raw: list[str], windows: bool) -> list[str]:
    """Names that stay the same when other devices come and go: RtMidi puts each
    port's number at the end of its name on Windows, and that number changes."""
    out: list[str] = []
    for name in raw:
        if windows:
            name = re.sub(r" \d+$", "", name)
        unique, n = name, 1
        while unique in out:
            n += 1
            unique = f"{name} ({n})"
        out.append(unique)
    return out


def split(data: bytes) -> list[bytes]:
    """The separate SysEx messages in a run of them."""
    return re.findall(rb"\xF0[^\xF7]*\xF7", data)


class Link:
    """A controller, open for sending (and receiving, if `hear`)."""

    def __init__(self, port: str, hear: bool = False, windows: bool | None = None):
        import rtmidi            # here, so Linux packages don't need it
        from .midi_io import MidiError
        self._rt, self._error = rtmidi, MidiError
        self._windows = sys.platform == "win32" if windows is None else windows
        self.heard: queue.Queue = queue.Queue()
        self.out, self.inp = rtmidi.MidiOut(name="Ouroboros Controllers"), None
        try:
            names = port_names(self.out.get_ports(), self._windows)
            if port not in names:
                raise MidiError(f"Port {port} was not found. Click Refresh and pick the "
                                "controller again.")
            self.out.open_port(names.index(port), "out")
            if hear:
                self.inp = rtmidi.MidiIn(name="Ouroboros Controllers")
                self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
                names = port_names(self.inp.get_ports(), self._windows)
                # Windows calls a device's extra ports "MIDIOUT2 (Name)" and "MIDIIN2 (Name)"
                name = next((n for n in (port, port.replace("MIDIOUT", "MIDIIN")) if n in names), None)
                if name is None:
                    raise MidiError("The controller can't be read through this port. Pick its "
                                    "other port in the list, if it has one.")
                self.inp.set_callback(lambda ev, _data=None: self.heard.put(bytes(ev[0])))
                self.inp.open_port(names.index(name), "in")
        except (rtmidi.RtMidiError, OSError) as e:
            self.close()
            raise MidiError(f"{e}\n\nThe port is probably in use by another program. Close "
                            "Bitwig, Ouroboros and the Akai or Morningstar editor, and try "
                            "again.") from e
        except MidiError:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self) -> None:
        for dev in (self.inp, self.out):
            if dev is not None:
                dev.close_port()
                dev.delete()
        self.inp = self.out = None

    def send(self, msg: bytes) -> None:
        try:
            self.out.send_message(list(msg))
        except (self._rt.RtMidiError, OSError) as e:
            raise self._error(f"{e}\n\nCheck that the controller is still plugged in.") from e

    def listen(self, quiet: float) -> bytes:
        """Every SysEx that arrives until nothing has for `quiet` seconds."""
        got = b""
        while True:
            try:
                msg = self.heard.get(timeout=quiet)
            except queue.Empty:
                return got
            if msg[:1] == b"\xF0":
                got += msg


def list_names() -> list[str]:
    import rtmidi
    out = rtmidi.MidiOut(name="Ouroboros Controllers")
    try:
        return port_names(out.get_ports(), sys.platform == "win32")
    finally:
        out.delete()


def send(port: str, data: bytes, gap_ms: int = 10, progress=None) -> None:
    messages = split(data)
    with Link(port) as link:
        for i, m in enumerate(messages, 1):
            link.send(m)
            time.sleep(gap_ms / 1000)
            if progress:
                progress(i, len(messages))
        time.sleep(0.2)          # let the last of it leave before closing the port


def request(port: str, messages: list[bytes], quiet: float, gap_ms: int = 10) -> bytes:
    with Link(port, hear=True) as link:
        for m in messages:
            link.send(m)
            time.sleep(gap_ms / 1000)
        return link.listen(quiet)
