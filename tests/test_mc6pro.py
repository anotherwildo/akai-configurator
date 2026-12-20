"""MC6 Pro SysEx and banks. Run: python3 tests/test_mc6pro.py"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ouroboros_controllers import mc6pro as mc  # noqa: E402
from ouroboros_controllers import ouroboros as ob  # noqa: E402


def test_checksum_and_frame():
    m = mc.sysex(0x04, (0, 0, 0x02, 0x7F, 0), bytes([1, 2, 20, 127, 15]))
    # Header, op1..op7, txn, two ignored bytes, payload, checksum, end.
    assert m[:8] == bytes([0xF0, 0x00, 0x21, 0x24, 0x06, 0x00, 0x70, 0x04])
    assert m[8:16] == bytes([0, 0, 0x02, 0x7F, 0, 0, 0, 0])
    assert m[16:21] == bytes([1, 2, 20, 127, 15])
    cs = 0
    for b in m[:-2]:
        cs ^= b
    assert m[-2] == cs & 0x7F and m[-1] == 0xF7
    assert all(b < 0x80 for b in m[1:-1])


def test_same_bytes_as_ouroboros_for_track_1():
    # Ouroboros (engine/src/mc6.rs, program_bank) writes preset A's press message as
    # sysex(0x04, [0, 0, 0x02, SAVE, 0], [PRESS, 0x02, 20, 127, ch-1]).
    bank = mc.ouroboros_bank()
    msgs = mc.switch_messages(0, bank.switches[0])
    press = msgs[3]
    assert press == mc.sysex(0x04, (0, 0, 0x02, 0x7F, 0), bytes([0x01, 0x02, 20, 127, 15]))
    hold = msgs[4]
    assert hold == mc.sysex(0x04, (0, 1, 0x02, 0x7F, 0), bytes([0x03, 0x02, 40, 127, 15]))
    empty = msgs[5]
    assert empty == mc.sysex(0x04, (0, 2, 0x00, 0x7F, 0), bytes(5))
    short = msgs[0]
    assert short[7] == 0x01 and short[16:16 + 32] == b"TRK 1".ljust(32)


def test_ouroboros_bank_matches_its_map():
    bank = mc.ouroboros_bank()
    assert len(bank.switches) == 24
    press = [s.messages[0].number for s in bank.switches]
    assert press[:6] == list(range(20, 26)) and press[6:12] == list(range(80, 86))
    assert press[12:18] == [60, 61, 63, 65, 66, 67] and press[18:] == list(range(50, 56))
    assert [s.messages[1].number for s in bank.switches[:12]] == list(range(40, 46)) + list(range(86, 92))
    assert all(m.channel == 16 for s in bank.switches for m in s.messages)
    # every switch gets a name and a colour
    assert all(s.short and s.long and s.led != mc.BLACK for s in bank.switches)
    for b in (bank, mc.bitwig_bank()):
        assert len(b.name) <= mc.NAME_LEN
        assert all(len(s.short) <= mc.NAME_LEN and len(s.long) <= mc.NAME_LEN for s in b.switches)
    # the CCs are the ones Ouroboros listens to by default
    defaults = {(b["cc"]) for b in ob._mc6_default_bindings()}
    assert all(m.number in defaults for s in bank.switches for m in s.messages)
    assert mc.ouroboros_action_cc("RecPlay:2") == 22 and mc.ouroboros_action_cc("MemoryNext") == 67


def test_whole_bank_and_colours():
    msgs = mc.bank_messages(mc.ouroboros_bank())
    assert len(msgs) == 1 + 24 * (3 + 16 + 1)
    other = mc.other_data_message(0, mc.ouroboros_bank().switches[0])
    led, txt, bg = mc.colour_index("Red"), mc.WHITE, mc.dim(mc.colour_index("Dark Red"))
    assert other[16:29] == bytes([0, 0, 0x7E, 0x7E, led, led, led, txt, txt, txt, bg, bg, bg])
    assert len(mc.COLOURS) == 50 and len({c.dim for c in mc.COLOURS}) == 50
    assert mc.dim(mc.colour_index("Gray")) == 68 and mc.dim(mc.WHITE) == 69


def test_pc_message_and_names():
    m = mc.Message(mc.PRESS, "pc", 5, 0, 3)
    raw = mc.message_message(2, 0, m)
    assert raw[10] == mc.MSG_PC and raw[16:20] == bytes([1, 2, 5, 2])
    assert mc.text("héllo", 8) == b"h?llo   "


def test_reply_parsing():
    reply = mc.sysex(0x32, (0, 9, 0, 0, 0), bytes([6, 3, 13, 6, 0, 16, 32, 32, 32]))
    r = mc.parse_reply(reply)
    assert r["checksum_ok"] and r["op2"] == 0x32
    info = mc.parse_info(r)
    assert info["model"] == 6 and info["firmware"] == "3.13.6.0" and info["messages"] == 16
    name = mc.sysex(0x21, (4, 5, 0, 0, 0), b"HELLO")
    two = mc.split_sysex(b"\x00" + name + reply)
    assert len(two) == 2 and mc.reply_text(mc.parse_reply(two[0])) == "HELLO"


def test_bank_file_round_trip():
    bank = mc.bitwig_bank()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "b.mc6bank"
        bank.save(p)
        again = mc.Bank.load(p)
        assert json.loads(p.read_text())["format"] == mc.BANK_FORMAT
    assert again == bank and again.switches[0].bitwig == "play"
    assert bank.problems() == []


def test_bitwig_script_runs():
    import shutil
    import subprocess
    from ouroboros_controllers import bitwig
    node = shutil.which("node")
    if not node:
        print("(node not installed; skipping the Bitwig script run)")
        return
    js, warnings = bitwig.mc6pro_script(mc.bitwig_bank())
    assert warnings == []
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "mc6.control.js"
        f.write_text(js)
        # CC 20 (PLAY), CC 26 (UNDO) and CC 32 (SCENE 1) on channel 15
        out = subprocess.run([node, str(here / "mock_bitwig.js"), str(f),
                              "[[190,20,127],[190,26,127],[190,32,127],[190,20,0]]"],
                             capture_output=True, text=True, check=True).stdout
    res = json.loads(out)
    calls = res["calls"]
    assert sum("togglePlay()" in c for c in calls) == 1, calls   # release (value 0) ignored
    assert any(c.endswith(".undo()") for c in calls)
    assert any("getScene(0).launch()" in c for c in calls)
    assert res["ledCalls"] > 0          # toggle switches light up through SysEx


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
