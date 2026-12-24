"""Talk to the controllers through ALSA's `amidi` tool (package: alsa-utils).

On macOS and Windows the same functions go through RtMidi (midi_portable.py).

Using amidi keeps the app free of compiled MIDI bindings. Note that a raw MIDI
port can only be opened by one program at a time, so close Bitwig (or disable
the controller in it) while sending or reading presets.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass


AMIDI = sys.platform.startswith("linux")


class MidiError(RuntimeError):
    pass


@dataclass
class Port:
    device: str   # e.g. hw:2,0,0
    name: str     # e.g. MIDI Mix MIDI 1

    def __str__(self) -> str:
        return f"{self.name}  ({self.device})" if self.device != self.name else self.name


def amidi_path() -> str:
    path = shutil.which("amidi")
    if not path:
        raise MidiError("The 'amidi' command was not found. Install it with:\n"
                        "  sudo apt install alsa-utils    (Debian/Ubuntu/Mint)\n"
                        "  sudo dnf install alsa-utils    (Fedora)\n"
                        "  sudo pacman -S alsa-utils      (Arch)")
    return path


def list_ports() -> list[Port]:
    if not AMIDI:
        from . import midi_portable
        return [Port(n, n) for n in midi_portable.list_names()]
    out = subprocess.run([amidi_path(), "-l"], capture_output=True, text=True, timeout=5).stdout
    ports = []
    for line in out.splitlines():
        m = re.match(r"^\s*(?:IO|I|O)\s+(hw:\d+,\d+(?:,\d+)?)\s+(.*)$", line)
        if m:
            ports.append(Port(m.group(1), m.group(2).strip()))
    return ports


def find_port(keywords: list[str]) -> Port | None:
    try:
        ports = list_ports()
    except Exception:
        return None
    for p in ports:
        low = p.name.lower().replace(" ", "")
        if any(k.lower().replace(" ", "") in low for k in keywords):
            return p
    return None


def send(port: str, data: bytes) -> None:
    if not AMIDI:
        from . import midi_portable
        midi_portable.send(port, data)
        return
    with tempfile.NamedTemporaryFile(suffix=".syx", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        r = subprocess.run([amidi_path(), "-p", port, "-s", path],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            raise MidiError(_explain(r.stderr, port))
    finally:
        os.unlink(path)


def request(port: str, message: bytes, wait: float = 2.0) -> bytes:
    """Send `message` and return whatever SysEx comes back within `wait` seconds."""
    data = (_amidi_request if AMIDI else _rtmidi_request)(port, message, wait)
    if not data:
        raise MidiError("The controller did not answer. Check that it is plugged in, that the "
                        "right port is selected and that no other program (e.g. Bitwig) "
                        "has the port open.")
    return data


def _rtmidi_request(port: str, message: bytes, wait: float) -> bytes:
    from . import midi_portable
    return midi_portable.request(port, [message], wait)


def _amidi_request(port: str, message: bytes, wait: float) -> bytes:
    fd, path = tempfile.mkstemp(suffix=".syx")
    os.close(fd)
    hexstr = " ".join(f"{b:02X}" for b in message)
    try:
        try:
            r = subprocess.run([amidi_path(), "-p", port, "-S", hexstr, "-r", path,
                                "-t", str(max(1, int(wait)))], capture_output=True, text=True,
                               timeout=wait + 4)
            if r.returncode != 0 and not os.path.getsize(path):
                raise MidiError(_explain(r.stderr, port))
        except subprocess.TimeoutExpired:
            pass
        with open(path, "rb") as f:
            data = f.read()
    finally:
        os.unlink(path)
    return data


def _explain(stderr: str, port: str) -> str:
    msg = stderr.strip() or "unknown error"
    if "busy" in msg.lower():
        msg += ("\n\nThe port is in use by another program. Close Bitwig (or turn the "
                "controller off in Bitwig's settings) and try again.")
    elif "no such" in msg.lower() or "cannot open" in msg.lower():
        msg += f"\n\nPort {port} was not found. Click Refresh and pick the controller again."
    return msg


def _interval_flag() -> str | None:
    """amidi's option for a pause between SysEx messages, if this amidi has one."""
    try:
        h = subprocess.run([amidi_path(), "--help"], capture_output=True, text=True,
                           timeout=5)
    except Exception:  # noqa: BLE001
        return None
    text = h.stdout + h.stderr
    m = re.search(r"(-i)\b[^\n]*(?:interval|delay)", text, re.I)
    return m.group(1) if m else None


def send_many(port: str, messages: list[bytes], gap_ms: int = 10,
              progress=None) -> None:
    """Send SysEx messages with a short gap between them, so the controller keeps up."""
    if not messages:
        return
    if not AMIDI:
        from . import midi_portable
        midi_portable.send(port, b"".join(messages), gap_ms, progress)
        return
    flag = _interval_flag()
    if flag:
        send_with_gap(port, b"".join(messages), flag, gap_ms)
        if progress:
            progress(len(messages), len(messages))
        return
    # Older amidi: send in small batches with a pause between them.
    import time
    step = 8
    for i in range(0, len(messages), step):
        send(port, b"".join(messages[i:i + step]))
        time.sleep(gap_ms * step / 1000)
        if progress:
            progress(min(i + step, len(messages)), len(messages))


def send_with_gap(port: str, data: bytes, flag: str, gap_ms: int) -> None:
    with tempfile.NamedTemporaryFile(suffix=".syx", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        r = subprocess.run([amidi_path(), "-p", port, "-s", path, flag, str(gap_ms)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise MidiError(_explain(r.stderr, port))
    finally:
        os.unlink(path)


def request_many(port: str, messages: list[bytes], gap_ms: int = 10, idle: int = 1) -> bytes:
    """Send several requests in one go and return every SysEx that comes back
    until the controller has been quiet for `idle` seconds."""
    if AMIDI:
        data = _amidi_request_many(port, messages, gap_ms, idle)
    else:
        from . import midi_portable
        data = midi_portable.request(port, messages, idle, gap_ms)
    if not data:
        raise MidiError("The MC6 Pro did not answer. Check that it is plugged into this "
                        "computer (not a hub), that the right port is selected, and that no "
                        "other program (the Morningstar editor, Ouroboros, Bitwig) has it open.")
    return data


def _amidi_request_many(port: str, messages: list[bytes], gap_ms: int, idle: int) -> bytes:
    fd, out = tempfile.mkstemp(suffix=".syx")
    os.close(fd)
    with tempfile.NamedTemporaryFile(suffix=".syx", delete=False) as f:
        f.write(b"".join(messages))
        src = f.name
    cmd = [amidi_path(), "-p", port, "-s", src, "-r", out, "-t", str(idle)]
    flag = _interval_flag()
    if flag:
        cmd += [flag, str(gap_ms)]
    try:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=30 + len(messages) * gap_ms / 1000)
            if r.returncode != 0 and not os.path.getsize(out):
                raise MidiError(_explain(r.stderr, port))
        except subprocess.TimeoutExpired:
            pass
        with open(out, "rb") as fh:
            data = fh.read()
    finally:
        os.unlink(out)
        os.unlink(src)
    return data
