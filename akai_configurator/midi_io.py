"""Talk to the controllers through ALSA's `amidi` tool (package: alsa-utils).

Using amidi keeps the app free of compiled MIDI bindings. Note that a raw MIDI
port can only be opened by one program at a time, so close Bitwig (or disable
the controller in it) while sending or reading presets.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass


class MidiError(RuntimeError):
    pass


@dataclass
class Port:
    device: str   # e.g. hw:2,0,0
    name: str     # e.g. MIDI Mix MIDI 1

    def __str__(self) -> str:
        return f"{self.name}  ({self.device})"


def amidi_path() -> str:
    path = shutil.which("amidi")
    if not path:
        raise MidiError("The 'amidi' command was not found. Install it with:\n"
                        "  sudo apt install alsa-utils    (Debian/Ubuntu/Mint)\n"
                        "  sudo dnf install alsa-utils    (Fedora)\n"
                        "  sudo pacman -S alsa-utils      (Arch)")
    return path


def list_ports() -> list[Port]:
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
    if not data:
        raise MidiError("The controller did not answer. Check that it is plugged in, that the "
                        "right port is selected and that no other program (e.g. Bitwig) "
                        "has the port open.")
    return data


def _explain(stderr: str, port: str) -> str:
    msg = stderr.strip() or "unknown error"
    if "busy" in msg.lower():
        msg += ("\n\nThe port is in use by another program. Close Bitwig (or turn the "
                "controller off in Bitwig's settings) and try again.")
    elif "no such" in msg.lower() or "cannot open" in msg.lower():
        msg += f"\n\nPort {port} was not found. Click Refresh and pick the controller again."
    return msg
