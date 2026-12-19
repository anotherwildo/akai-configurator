# Akai Configurator (Linux)

A desktop app for setting up the **Akai MIDImix** and **Akai MPD218** on Linux. It replaces
Akai's editors, which only run on Windows and Mac.

* **Edit** every knob, fader, button and pad on a picture of the hardware.
* **Send** presets to the controllers, or **read** them back.
* **Open and save** `.midimix` and `.mpd218` files. These are the same files Akai's own
  editors use.
* **Play the Ouroboros looper** from both controllers: pick a looper action for each
  control and export a ready-to-import Ouroboros MIDI map.
* **Export Bitwig Studio controller scripts** that match your mappings.
* Your work is saved automatically and comes back the next time you open the app.

## Install

```bash
sudo apt install alsa-utils python3-venv     # Fedora: sudo dnf install alsa-utils
cd akai-configurator
./install.sh
```

Then start **Akai Configurator** from your applications menu, or run `akai-configurator`.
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
   Akai*, add *MIDImix (Akai Configurator)* and *MPD218 (Akai Configurator)*, and pick each
   device's ports.

> Only one program can use a controller's raw MIDI port at a time. Close Bitwig, or turn the
> controller off in Bitwig, while you send or read presets.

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
akai_configurator/mpd218.py   MPD218 preset model + SysEx encode/decode
akai_configurator/midimix.py  MIDImix preset model + SysEx encode/decode
akai_configurator/midi_io.py  Send/receive via ALSA amidi
akai_configurator/bitwig.py   Bitwig .control.js generator
akai_configurator/ouroboros.py Ouroboros looper MIDI map export
akai_configurator/gui/        Qt (PySide6) interface
tests/                        Round-trip tests against real preset files + mock Bitwig host
```

Run the tests with `python3 tests/test_formats.py`.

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
sudo apt install akai-configurator
```

**Arch Linux:** from the AUR, for example `yay -S akai-configurator`.

These packages are built from this repository's release tags by
[anotherwildo/packages](https://github.com/anotherwildo/Packages).

## Install from Copr (Fedora)

```bash
sudo dnf copr enable anotherwildo/apps
sudo dnf install akai-configurator
```

New versions then arrive with your normal `sudo dnf upgrade` (or in Discover). If you
installed Akai Configurator earlier with `install.sh`, run `./uninstall.sh` first so the old copy
doesn't shadow the packaged one.

## Publishing a release

1. Bump `version` in `pyproject.toml` and add an entry to `%changelog` in
   `packaging/akai-configurator.spec`.
2. Commit, then tag and push: `git tag vX.Y.Z && git push origin main vX.Y.Z`.

The **Copr release** workflow checks the tag matches `pyproject.toml` and starts a build in
the `anotherwildo/apps` Copr project. The **RPM build** workflow test-builds and installs
the package on every push. It needs the repository secret `COPR_CONFIG` (your token from
<https://copr.fedorainfracloud.org/api/>) and the repository variable `COPR_PROJECT` set to
`anotherwildo/apps`.
