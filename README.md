# mb140-panda-tvpatch

Unofficial patches and a "Panda" UI theme for TVs built on the **Vestel MB140** board
(firmware **V.2.45.1.2**, application `aurora.elf`).

![Panda theme artwork](docs/img/showcase.png)

> ⚠️ **Use at your own risk.** You flash the SPI flash of your TV over its service UART.
> A mistake can brick the set and needs a hardware programmer to recover.
> The patches are only checked on one board with one firmware version. This project
> is not affiliated with Vestel or any TV brand.

**This repository contains no firmware.** The build script reads a dump of *your own*
TV's flash and writes a patched copy. Firmware files (`*.bin`, `*.elf`) are excluded
by `.gitignore`. Please don't upload them anywhere: they are copyrighted and specific
to each device.

## What it changes

| # | Change | Why |
|---|--------|-----|
| 1, 5 | CEC popups ("remote controls …", HDMI-control hint) close after **0.5 s** instead of 3 s or 15 s | They block the picture after every input switch |
| 2, 3 | **Quick Standby** item shown in *Settings → Other* | Hidden on this brand profile |
| 4 | Version shown as `V.2.45.1.107` | Easy to tell a patched set from a stock one |
| 6 | Menu *Power Up Mode* is respected after a mains power cut | Stock firmware ignores it when an internal flag gets reset |
| 7, 8 | After mains power-on, the TV goes to **quick standby** with the backlight kept off (no flash), not deep standby | The first power-on with the remote is instant |
| 9 | The main menu does not open by itself after power-on (5 s after leaving quick standby, 25 s after a cold boot) | Sets without tuned channels pop it up every time |
| 10 | *(optional, `--fast-hdmi`, experimental)* The first HDMI source selection after boot no longer cuts hot-plug again | Picture from the HDMI device appears sooner after a cold start |
| 11 | *(optional, `--defer-db-backup 20000`, experimental)* The settings DB is flushed to flash 20 s after boot instead of during boot | Less flash and CPU contention while the app starts |
| 12 | *(optional, `--qs-delay 4000`, experimental)* After mains power-on the TV enters quick standby 4 s after the UI starts, once CEC is running, instead of right away | The first CEC power-on from a source after a mains cut works on the first press |
| 13 | *(optional, `--qs-hours 3`, experimental)* Quick standby lasts only H hours, then the TV falls back to deep standby | Fast power-on in the evening, ~0.5 W instead of ~5 W overnight |
| 14 | *(optional, `--no-lang-menu`)* The menu-language item disappears from Settings > System > Language | Use with `--langs eng`: one UI language, nothing to switch |
| 15 | *(optional, `--cec-fast-poll`)* At CEC start the TV polls only addresses 1–5 before routing, and waits 20 ms instead of 50 ms after each poll | `<Set Stream Path>` reaches the source ~1.2 s sooner, so the HDMI picture appears ~1.3 s sooner |
| L | *(optional, `build.sh --langs eng,cze`)* The language profile keeps text only for the listed languages (1.7 MB → 0.16 MB) | The app parses the dictionary twice during boot; a smaller file shortens startup. Texts missing in the selected menu language fall back to English (the dictionary builder does this) |
| UI | **Panda theme**: graphite backgrounds, bamboo-green accents, flat icons, a panda as the Home icon, a new welcome screen | Modern look. Text, fonts and layout stay as in stock |

Technical details: [docs/PATCHES.md](docs/PATCHES.md). Every patch checks the original
instruction words first, so a different firmware build stops with an `AssertionError`
instead of producing a broken binary.

## Build

Linux or WSL:

```bash
sudo apt install squashfs-tools python3-venv
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
./build.sh /path/to/your/mtd3_dump.bin out/
```

The output, `out/mtd3_patched.bin`, is exactly `0xa90000` bytes: a full mtd3 ("VENDOR")
partition image.

Options:

- `./build.sh dump.bin out/ --no-ui` builds only the binary patches, without the theme.
- `./build.sh dump.bin out/ --langs eng,cze` trims `mb140_langprofile.bin` to the listed
  languages (`tools/trim_langprofile.py`).
- `./build.sh dump.bin out/ -- --cec-ms 1000 --no-no-menu` passes extra options to
  `tools/patch_elf.py`. Run `python tools/patch_elf.py -h` to list them.
- `python ui/build_ui.py dynamic_ui/ out/ --dump png/` themes only the UI bundle and
  writes every image as a separate file for inspection.
- `python ui/build_ui.py --showcase showcase.png` renders the project's own artwork.

## Flash

See [docs/FLASHING.md](docs/FLASHING.md). Make a full backup first.

## Česky

Neoficiální úpravy firmwaru pro televize s deskou Vestel MB140 (FW V.2.45.1.2):

- CEC hlášky zmizí po 0,5 s.
- V menu je položka Quick Standby.
- Po výpadku proudu se televize potichu přepne do rychlého standby, bez probliknutí.
- Po zapnutí se samo neotevře hlavní menu.
- Vzhled „Panda“.
- Volitelně (experimentální): rychlejší HDMI po studeném startu, odložená záloha
  nastavení, přechod do rychlého standby až po startu CEC (zapnutí přes CEC napoprvé)
  a rychlý standby jen na pár hodin, potom úsporný hluboký standby. Volba `--langs eng,cze` ponechá texty jen v češtině a angličtině, takže start je rychlejší.

Repozitář neobsahuje žádný firmware. `build.sh` upraví zálohu z vlastní televize a
postup nahrání je v [docs/FLASHING.md](docs/FLASHING.md). Vše děláte na vlastní riziko.

## License

The code and the artwork drawn by it are under the [MIT](LICENSE) licence. Vestel, MB140
and all brand names belong to their owners.
