# Ouroboros Controllers

A desktop app for setting up the **Akai MIDImix**, the **Akai MPD218** and the **Morningstar
MC6 Pro** on Linux, macOS and Windows, for the [Ouroboros](https://github.com/anotherwildo/ouroboros) looper and
Bitwig Studio. It does the job of Akai's editors, which have no Linux version, and lets you
program the MC6 Pro without Morningstar's browser editor.

*Formerly **Akai Configurator**. Version 2.0 picks up your saved work from the old app, the
`akai-configurator` command still starts it, and the packages replace the old ones. It comes
with Ouroboros: installing Ouroboros installs this app too.*

* **Edit** every knob, fader, button and pad on a picture of the hardware.
* **Send** presets to the controllers, or **read** them back.
* **Open and save** `.midimix` and `.mpd218` files. These are the same files Akai's own
  editors use.
* **Program the MC6 Pro**: name all 24 switches, give each its own LED, text and screen
  colours and up to 16 CC or program-change messages, and write the bank to the pedal.
  One click sets up the Ouroboros looper bank or a Bitwig bank.
* **Play the Ouroboros looper** from both Akai controllers: pick a looper action for each
  control and export a ready-to-import Ouroboros MIDI map.
* **Export Bitwig Studio controller scripts** that match your mappings.
* Your work is saved automatically and comes back the next time you open the app.

## Install on macOS or Windows

Download it from the [latest release](https://github.com/anotherwildo/akai-configurator/releases)
that has a Mac or Windows file:

- **Mac:** `Ouroboros-Controllers-…-macOS-Apple-Silicon.dmg` (M1 or later) or
  `Ouroboros-Controllers-…-macOS-Intel.dmg`. Open it and drag Ouroboros Controllers to Applications.
- **Windows 10 or 11:** run `Ouroboros-Controllers-…-Windows-Setup.exe`.

Until the downloads are signed, your system warns you the first time:

- **Mac:** open Ouroboros Controllers once, then go to **System Settings > Privacy & Security**
  and click **Open Anyway**.
- **Windows:** click **More info**, then **Run anyway**.

## Install on Linux from the download

```bash
sudo apt install alsa-utils python3-venv     # Fedora: sudo dnf install alsa-utils
cd ouroboros-controllers
./install.sh
```

Then start **Ouroboros Controllers** from your applications menu, or run `ouroboros-controllers`.
To try it without installing, run `pip install PySide6`, then `./run.sh`.
To remove it, run `./uninstall.sh`.

## Using it

1. Plug in the controllers and click **Refresh** next to *MIDI port*. The app selects the
   right port on its own.
2. Click a control on the picture and change it in the **Selected control** panel.
3. Click **Send to device**. On the MPD218, first choose which of its 16 presets to overwrite
   (*Device preset*). Then select that preset on the unit: hold **Prog Select** and press
   the pad with that number.
4. Open the **Bitwig** tab, choose what each row or bank should control, and click
   **Export Bitwig scripts**. In Bitwig, go to *Settings → Controllers → Add controller →
   Akai*, add *MIDImix (Ouroboros Controllers)* and *MPD218 (Ouroboros Controllers)*, and pick each
   device's ports.

> Only one program can use a controller's raw MIDI port at a time. Close Bitwig, or turn the
> controller off in Bitwig, while you send or read presets.

### MC6 Pro

The **MC6 Pro** tab shows the pedal's six switches (top row D E F, bottom row A B C) on four
pages, A–X. Click a switch to change its names, colours, toggle and blink, and its messages:
what it sends on *Press*, *Hold (long press)* and so on, as CC or program change, on which
channel and toggle position.

* **Ouroboros layout** fills in the looper bank, with a name and colours for every switch:

  | Page | Switches | Press | Hold | Colours |
  |---|---|---|---|---|
  | 1 | TRK 1–6 | Rec/dub/play (CC 20–25) | Undo/redo (CC 40–45) | Red |
  | 2 | STOP 1–6 | Stop (CC 80–85) | Clear (CC 86–91) | Orange |
  | 3 | ALL, UNDO, RHYTHM, TAP, MEM −, MEM + | CC 60, 61, 63, 65, 66, 67 | | Green, blue, orange, white, light blue |
  | 4 | FX 1–6 | Track FX (CC 50–55) | | Aqua |

  All on channel 16, the same messages Ouroboros listens for. While Ouroboros runs it lights
  the switches itself to show each track's state. For a single switch, pick the actions under
  *Ouroboros* and click **Set**.
* **Bitwig layout** fills in transport, track and scene switches on channel 15. Each switch's
  *In Bitwig* action goes into the MC6 Pro script on the **Bitwig** tab, and switches that turn
  something on (play, record, arm, metronome…) light up in their LED colour while it's on.
* **Write bank to MC6 Pro** replaces the bank *showing on the pedal* and nothing else, so
  select an empty bank on the MC6 Pro first. Close the Morningstar editor, Ouroboros and
  Bitwig first, so the port is free. Plug the pedal straight into the computer: some USB hubs
  don't work with it.
* **Read names from MC6 Pro** reads the bank's name and every switch's names. Morningstar's
  published SysEx can't read messages or colours back, so keep your banks with **Save as…**
  (`.mc6bank` files) and **Open…** them later.

The tab writes banks with Morningstar's
[SysEx documentation for external applications](https://help.morningstar.io/en/article/sysex-documentation-for-external-applications-1n7gb7c/).

### Ouroboros

The **Ouroboros** tab sets what each control does in the
[Ouroboros](https://github.com/anotherwildo/ouroboros) looper. **Looper layout** fills in a
ready-to-play setup:

| Controller | Looper layout |
|---|---|
| MIDImix strips 1–6 | Mute = rec/dub/play, Rec Arm = stop/clear, Solo + Mute = undo/redo, top knob = FX mix, fader = level |
| MIDImix strips 7–8 | All start/stop, undo last, rhythm, tap tempo, memory −/+; fader 7 = rhythm level, master = output |
| MPD218 pad bank A | Bottom two rows rec/dub/play 1–6, top two rows stop/clear 1–6, plus all start/stop, undo last, rhythm, tap tempo |
| MPD218 pad banks B / C | Undo, track FX, memories, stop all / reverse, stop, count-in, input FX, play and rec modes |
| MPD218 knob banks A / B / C | Track levels 1–6 / FX mix 1–6 / output and rhythm level |

Then either **Export map file…** and choose *Import map…* under *MC6 Pro & MIDI* in Ouroboros
(this works in the plugin too), or close the Ouroboros app and click **Add to Ouroboros now**.
Both keep Ouroboros's MC6 Pro switches unless you tick *Replace Ouroboros's whole map*.
Ouroboros tells controls apart by the message they send, not by device, so if an MPD218 knob
sends the same CC as a MIDImix control, **Fix clashes** moves it to another channel; then send
the MPD218 preset again. With the MIDImix's factory button notes, its Mute and Rec Arm lights
follow the looper.

### What the Bitwig scripts do

| MIDImix | Default in Bitwig (you can change it) |
|---|---|
| Faders 1–8 | Volume of tracks 1–8 in the current bank |
| Master fader | Master track volume, or the selected track's volume |
| Knob rows | Send 1 / Send 2 / Pan. Other choices: Send 3–4, the selected device's remote controls, or user-mappable |
| Mute / Rec Arm rows, Solo layer | Mute / Arm / Solo. Other choices: Select, user-mappable, or nothing. The LEDs follow Bitwig |
| Bank ◀ ▶ | Move the 8-track bank left or right |

| MPD218 | In Bitwig |
|---|---|
| Pads | Play the selected instrument. Notes, aftertouch, program and bank changes go straight through |
| Knob bank A / B / C | Choose for each bank: the selected device's remote controls 1–6, the selected track's volume, pan and sends, or user-mappable |

| MC6 Pro | In Bitwig (*Add controller → Morningstar → MC6 Pro (Ouroboros Controllers)*) |
|---|---|
| Each switch | Its *Press* message does the switch's *In Bitwig* action: play, stop, record, overdub, metronome, tap tempo, loop, punch in/out, undo/redo, previous/next track, arm/mute/solo the selected track, stop its clips, launch scenes 1–8, scroll scenes, remote pages, device on/off, or user-mappable |
| Lights | Switches that turn something on show their LED colour while it's on and go dark when it's off |

Relative knobs ("Inc/Dec 2") move Bitwig parameters step by step. NRPN knobs are left
unmapped, and the export tells you so.

## Formats and how sure we are

* **MPD218**: the format is fully known. Every Akai factory preset loads and saves byte for
  byte. This matches the mpd-utils project, which sends the same bytes with `amidi`.
* **MIDImix**: the file layout is checked against `.midimix` files saved by Akai's MIDImix
  Editor, and these also load and save byte for byte. The command for *sending* to the unit
  follows Akai's usual pattern (`0x64`) but hasn't been tested on a MIDImix yet. If the
  MIDImix ignores a sent preset, turn on **Options → send using the file's dump command
  (0x67)** and try again. You can always check by moving a knob and watching its CC in
  `aseqdump`.
* The Bank ◀ ▶ and Solo buttons on the MIDImix can't be reassigned. They always send notes
  25, 26 and 27.

## Files

```
ouroboros_controllers/mpd218.py   MPD218 preset model + SysEx encode/decode
ouroboros_controllers/midimix.py  MIDImix preset model + SysEx encode/decode
ouroboros_controllers/midi_io.py  Send/receive via ALSA amidi (Linux)
ouroboros_controllers/midi_portable.py  The same via RtMidi (macOS and Windows)
ouroboros_controllers/bitwig.py   Bitwig .control.js generator
ouroboros_controllers/ouroboros.py Ouroboros looper MIDI map export
ouroboros_controllers/mc6pro.py   MC6 Pro banks, colours and SysEx
ouroboros_controllers/gui/        Qt (PySide6) interface
tests/                        Round-trip tests against real preset files + mock Bitwig host
```

Run the tests with `python3 tests/test_formats.py`, `python3 tests/test_ouroboros.py` and
`python3 tests/test_mc6pro.py`.

## License

GPL-3.0-or-later. See `LICENSE`.

## Credits

The MPD218 format is documented by Simon Wood's
[mpd-utils](https://github.com/mungewell/mpd-utils), and the MPD218 factory presets in
`tests/samples` come from that project. The MIDImix sample presets come from
[arakash92/akai-midimix](https://github.com/arakash92/akai-midimix) and
[mfeyx/akai-midimix-bitwig](https://github.com/mfeyx/akai-midimix-bitwig).

## Install on Debian, Ubuntu or Arch

**Debian 13 and Ubuntu 26.04:** add the apt repository once, then install as usual. Updates come with `sudo apt upgrade`.

```bash
sudo curl -fsSLo /etc/apt/keyrings/wildo-apps.gpg https://anotherwildo.github.io/Packages/wildo-apps.gpg
sudo curl -fsSLo /etc/apt/sources.list.d/wildo-apps.sources https://anotherwildo.github.io/Packages/wildo-apps.sources
sudo apt update
sudo apt install ouroboros-controllers
```

**Arch Linux:** from the AUR, for example `yay -S ouroboros-controllers`.

These packages are built from this repository's release tags by
[anotherwildo/packages](https://github.com/anotherwildo/Packages).

## Install from Copr (Fedora)

```bash
sudo dnf copr enable anotherwildo/apps
sudo dnf install ouroboros-controllers
```

New versions then arrive with your normal `sudo dnf upgrade` (or in Discover). If you
installed Ouroboros Controllers earlier with `install.sh`, run `./uninstall.sh` first so the old copy
doesn't shadow the packaged one.

## Publishing a release

1. Bump `version` in `pyproject.toml` and add an entry to `%changelog` in
   `packaging/ouroboros-controllers.spec`.
2. Commit, then tag and push: `git tag vX.Y.Z && git push origin main vX.Y.Z`.
3. Publish a release for the tag on GitHub. The **macOS and Windows** workflow builds the
   Mac disk images and the Windows installer and attaches them.

The **Copr release** workflow checks the tag matches `pyproject.toml` and starts a build in
the `anotherwildo/apps` Copr project. The **RPM build** workflow test-builds and installs
the package on every push. It needs the repository secret `COPR_CONFIG` (your token from
<https://copr.fedorainfracloud.org/api/>) and the repository variable `COPR_PROJECT` set to
`anotherwildo/apps`.
