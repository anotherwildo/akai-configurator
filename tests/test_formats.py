"""Run with:  python3 -m pytest tests   (or just: python3 tests/test_formats.py)"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ouroboros_controllers import bitwig  # noqa: E402
from ouroboros_controllers.midimix import MidimixPreset  # noqa: E402
from ouroboros_controllers.mpd218 import Mpd218Preset, FILE_SIZE  # noqa: E402

HERE = Path(__file__).parent
SAMPLES = HERE / "samples"


def test_mpd218_roundtrip_factory_presets():
    files = sorted(SAMPLES.glob("*.mpd218"))
    assert files
    for f in files:
        raw = f.read_bytes()
        assert Mpd218Preset.from_sysex(raw).to_sysex() == raw, f.name


def test_mpd218_default_and_dict():
    p = Mpd218Preset(name="Test", tempo=200)
    raw = p.to_sysex(5)
    assert len(raw) == FILE_SIZE and raw[7] == 5
    q = Mpd218Preset.from_sysex(b"\x00junk" + raw)
    assert q.tempo == 200 and q.name == "Test"
    assert Mpd218Preset.from_dict(json.loads(json.dumps(q.to_dict()))).to_sysex() == raw


def test_midimix_roundtrip_editor_files():
    files = sorted(SAMPLES.glob("*.midimix"))
    assert files
    for f in files:
        raw = f.read_bytes()
        p = MidimixPreset.from_sysex(raw)
        assert p.to_file_bytes() == raw, f.name
        w = p.to_write_message()
        assert w[2] == 0x7F and w[4] == 0x64 and w[7:] == raw[7:]


def test_midimix_factory_has_no_conflicts():
    assert MidimixPreset().conflicts() == []


def test_bitwig_scripts_run_in_mock_host():
    node = shutil.which("node")
    if not node:
        return
    with tempfile.TemporaryDirectory() as d:
        files, _ = bitwig.export(Path(d), MidimixPreset(), Mpd218Preset(), bitwig.DEFAULT_OPTIONS)
        mm, mpd = files
        out = subprocess.run([node, str(HERE / "mock_bitwig.js"), str(mm),
                              "[[176,19,100],[144,1,127],[176,16,10]]"],
                             capture_output=True, text=True, check=True).stdout
        calls = json.loads(out)["calls"]
        assert any("getItemAt(0).volume().set(100,128)" in c for c in calls)
        assert any("getItemAt(0).mute().toggle()" in c for c in calls)
        assert any("sendBank().getItemAt(0).set(10,128)" in c for c in calls)
        out = subprocess.run([node, str(HERE / "mock_bitwig.js"), str(mpd), "[[176,3,64]]"],
                             capture_output=True, text=True, check=True).stdout
        assert any("getParameter(0).set(64,128)" in c for c in json.loads(out)["calls"])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
