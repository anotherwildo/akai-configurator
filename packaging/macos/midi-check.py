"""Sends and reads presets over real MIDI on a Mac, with simulated controllers
behind ports named like the real ones (the build runs this)."""
import queue
import threading
import time

import rtmidi

from ouroboros_controllers import mc6pro, midi_io
from ouroboros_controllers.midimix import MidimixPreset
from ouroboros_controllers.mpd218 import Mpd218Preset


class Controller:
    def __init__(self, name, answers):
        self.got, self.inbox, self.answers = [], queue.Queue(), answers
        self.hears, self.says = rtmidi.MidiIn(name=name), rtmidi.MidiOut(name=name)
        self.hears.ignore_types(sysex=False)
        self.hears.set_callback(lambda ev, _: self.inbox.put(bytes(ev[0])))
        self.hears.open_virtual_port(name)
        self.says.open_virtual_port(name)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            m = self.inbox.get()
            self.got.append(m)
            if m in self.answers:
                self.says.send_message(list(self.answers[m]))


mix, pads = MidimixPreset(), Mpd218Preset(name="MAC", tempo=99)
mix.faders[0].number = 77
bank = mc6pro.bank_messages(mc6pro.ouroboros_bank())
ask = [mc6pro.request(mc6pro.REQ_SHORT, p) for p in range(24)]
devices = {
    "MIDI Mix": Controller("MIDI Mix", {MidimixPreset.query_message(): mix.to_file_bytes()}),
    "MPD218": Controller("MPD218", {Mpd218Preset.query_message(4): pads.to_sysex(4)}),
    "Morningstar MC6 Pro": Controller("Morningstar MC6 Pro", {a: a for a in ask})}
time.sleep(0.5)
print("ports:", [str(p) for p in midi_io.list_ports()])
assert {p.device for p in midi_io.list_ports()} == set(devices)

raw = midi_io.request("MIDI Mix", MidimixPreset.query_message(), wait=1)
assert MidimixPreset.from_sysex(raw).faders[0].number == 77
raw = midi_io.request("MPD218", Mpd218Preset.query_message(4), wait=1)
assert raw == pads.to_sysex(4)
midi_io.send("MPD218", pads.to_sysex(9))
midi_io.send_many("Morningstar MC6 Pro", bank)
time.sleep(0.5)
assert devices["MPD218"].got[-1] == pads.to_sysex(9)
assert devices["Morningstar MC6 Pro"].got == bank, len(devices["Morningstar MC6 Pro"].got)
assert midi_io.request_many("Morningstar MC6 Pro", ask) == b"".join(ask)
print(f"presets work over MIDI ({len(bank)} messages to the MC6 Pro)")
