"""Ouroboros map export. Run: python3 tests/test_ouroboros.py"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ouroboros_controllers import ouroboros as ob  # noqa: E402
from ouroboros_controllers.midimix import MidimixPreset  # noqa: E402
from ouroboros_controllers.mpd218 import Mpd218Preset  # noqa: E402


def test_action_list_matches_ouroboros():
    # Same 69 actions, same order as Action::all() in Ouroboros.
    assert len(ob.ACTIONS) == 6 * 7 + 13 + 6 + 6 + 2
    assert ob.ACTIONS[0].to_json() == {"RecPlay": 0}
    assert ob.BY_KEY["AllStartStop"].to_json() == "AllStartStop"


def test_default_layout_factory_presets():
    mm, mpd = MidimixPreset(), Mpd218Preset()
    doc, warnings = ob.map_document(ob.default_assignments(), mm, mpd)
    assert any("same cc" in w for w in warnings)        # default knob CCs overlap the MIDImix
    assert ob.fix_clashes(ob.default_assignments(), mm, mpd) > 0
    assert all(d.channel == 2 for d in mpd.dials[1][:1])
    doc, warnings = ob.map_document(ob.default_assignments(), mm, mpd)
    assert warnings == [], warnings
    b = doc["bindings"]
    assert doc["format"] == "ouroboros-midi-map" and doc["controllers"] == ["MIDI Mix", "MPD218"]
    fader1 = next(x for x in b if x["action"] == {"TrackLevel": 0} and not x["note"] and x["cc"] == 19)
    assert fader1["channel"] == 1
    mute1 = next(x for x in b if x["action"] == {"RecPlay": 0} and x["note"] and x["cc"] == 1)
    assert mute1["channel"] == 1
    pad1 = next(x for x in b if x["action"] == {"RecPlay": 0} and x["channel"] == 10)
    assert pad1 == {"channel": 10, "cc": 36, "note": True, "program": False, "toggle": False,
                    "action": {"RecPlay": 0}}
    msgs = [(x["note"], x["program"], x["channel"], x["cc"]) for x in b]
    assert len(msgs) == len(set(msgs))


def test_wrong_kind_and_relative_knobs_are_skipped():
    mpd = Mpd218Preset()
    mpd.dials[0][0].type = 3
    a = {"mpd.dial.0.0": "TrackLevel:0", "mm.fader.0": "RecPlay:0"}
    doc, w = ob.map_document(a, MidimixPreset(), mpd)
    assert doc["bindings"] == [] and len(w) == 2


def test_install_merges_and_keeps_mc6():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "ouroboros" / "app.json"
        mm, mpd = MidimixPreset(), Mpd218Preset()
        ob.fix_clashes(ob.default_assignments(), mm, mpd)
        doc, _ = ob.map_document(ob.default_assignments(), mm, mpd)
        ob.install(doc, path=f)
        state = json.loads(f.read_text())
        bindings = state["mapping"]["bindings"]
        assert any(x["channel"] == 16 and x["cc"] == 20 for x in bindings)  # MC6 kept
        assert len(bindings) == len(ob._mc6_default_bindings()) + len(doc["bindings"])
        state["config"] = {"keep": 1}
        f.write_text(json.dumps(state))
        ob.install(doc, path=f)            # again: no duplicates, other settings kept
        state2 = json.loads(f.read_text())
        assert state2["config"] == {"keep": 1}
        assert len(state2["mapping"]["bindings"]) == len(bindings)
        ob.install(doc, replace=True, path=f)
        assert len(json.loads(f.read_text())["mapping"]["bindings"]) == len(doc["bindings"])
        assert (f.parent / "app.json.bak").exists()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
