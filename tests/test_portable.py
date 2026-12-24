"""The macOS and Windows MIDI code, against a stand-in for RtMidi with simulated
controllers on the other end, and what each system does its own way."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ouroboros_controllers import mc6pro, midi_io, midi_portable, ouroboros, paths  # noqa: E402
from ouroboros_controllers.midimix import MidimixPreset  # noqa: E402
from ouroboros_controllers.mpd218 import Mpd218Preset  # noqa: E402


class FakeError(Exception):
    pass


@pytest.fixture
def rt(monkeypatch):
    mod = types.SimpleNamespace(ins=[], outs=[], made=[], busy=False, answer={}, got=[],
                                RtMidiError=FakeError)

    class Dev:
        def __init__(self, name=""):
            self.opened, self.deleted, self.cb = None, False, None
            mod.made.append(self)

        def get_ports(self):
            return list(mod.ins if isinstance(self, In) else mod.outs)

        def open_port(self, i, name):
            if mod.busy:
                raise FakeError("busy")
            self.opened = self.get_ports()[i]

        def close_port(self):
            pass

        def delete(self):
            self.deleted = True

    class In(Dev):
        def ignore_types(self, sysex, timing, active_sense):
            assert not sysex

        def set_callback(self, cb):
            self.cb = lambda m: cb((list(m), 0.0), None)

    class Out(Dev):
        def send_message(self, m):
            m = bytes(m)
            assert m[0] == 0xF0 and m.index(0xF7) == len(m) - 1, "one message at a time"
            mod.got.append(m)
            for ear in mod.made:
                if ear.cb and ear.opened and not ear.deleted and m in mod.answer:
                    ear.cb([0xB0, 1, 1])
                    ear.cb(mod.answer[m])

    mod.MidiIn, mod.MidiOut = In, Out
    monkeypatch.setitem(sys.modules, "rtmidi", mod)
    monkeypatch.setattr(midi_io, "AMIDI", False)
    return mod


def closed(rt):
    return all(d.deleted for d in rt.made)


def test_presets_out_and_back(rt):
    rt.ins = rt.outs = ["MIDI Mix", "MPD218"]
    assert [str(p) for p in midi_io.list_ports()] == ["MIDI Mix", "MPD218"]
    assert midi_io.find_port(["midimix"]).device == "MIDI Mix"
    mix, mpd = MidimixPreset(), Mpd218Preset(name="Test", tempo=200)
    mix.faders[0].number = 77
    rt.answer = {MidimixPreset.query_message(): mix.to_file_bytes(),
                 Mpd218Preset.query_message(5): mpd.to_sysex(5)}
    raw = midi_io.request("MIDI Mix", MidimixPreset.query_message(), wait=0.1)
    assert raw == mix.to_file_bytes() and MidimixPreset.from_sysex(raw).faders[0].number == 77
    assert midi_io.request("MPD218", Mpd218Preset.query_message(5), wait=0.1) == mpd.to_sysex(5)
    midi_io.send("MPD218", mpd.to_sysex(3))
    assert rt.got[-1] == mpd.to_sysex(3) and closed(rt)


def test_a_whole_mc6_bank_goes_message_by_message(rt):
    rt.ins = rt.outs = ["Morningstar MC6 Pro"]
    msgs, seen = mc6pro.bank_messages(mc6pro.ouroboros_bank()), []
    midi_io.send_many("Morningstar MC6 Pro", msgs, gap_ms=0, progress=lambda i, n: seen.append((i, n)))
    assert rt.got == list(msgs) and seen[-1] == (len(msgs), len(msgs))
    a, b = mc6pro.request(mc6pro.REQ_INFO), mc6pro.request(mc6pro.REQ_BANK)
    rt.answer = {a: a, b: b}
    assert midi_portable.request("Morningstar MC6 Pro", [a, b], 0.1, gap_ms=0) == a + b


def test_what_goes_wrong_is_explained(rt):
    rt.ins = rt.outs = ["MIDI Mix"]
    q = MidimixPreset.query_message()
    with pytest.raises(midi_io.MidiError, match="did not answer"):
        midi_io.request("MIDI Mix", q, wait=0.05)
    with pytest.raises(midi_io.MidiError, match="not found"):
        midi_io.send("MPD218", q)
    rt.busy = True
    with pytest.raises(midi_io.MidiError, match="another program"):
        midi_io.send("MIDI Mix", q)
    assert closed(rt)


def test_windows_port_names(rt, monkeypatch):
    rt.outs, rt.ins = ["Synth 0", "MIDIOUT2 (MC6 Pro) 1"], ["MIDIIN2 (MC6 Pro) 0"]
    with midi_portable.Link("MIDIOUT2 (MC6 Pro)", hear=True, windows=True) as link:
        assert link.out.opened == "MIDIOUT2 (MC6 Pro) 1" and link.inp.opened == "MIDIIN2 (MC6 Pro) 0"
    assert midi_portable.port_names(["A 0", "A 1"], True) == ["A", "A (2)"]


def test_files_go_where_each_system_keeps_them(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(paths.Path, "home", classmethod(lambda c: tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setattr(sys, "platform", "darwin")
    assert ouroboros.config_file() == tmp_path / "Library/Application Support/ouroboros/app.json"
    assert paths.bitwig_scripts() == tmp_path / "Documents/Bitwig Studio/Controller Scripts"
    monkeypatch.setattr(sys, "platform", "linux")
    assert ouroboros.config_file() == tmp_path / ".config/ouroboros/app.json"
    assert paths.bitwig_scripts() == tmp_path / "Bitwig Studio/Controller Scripts"


def test_this_computer():
    assert paths.bitwig_scripts().name == "Controller Scripts"
    if sys.platform == "win32":
        assert "%" not in str(paths.bitwig_scripts())
    assert ouroboros.ouroboros_running() is False
