# Patch details

Target: `aurora.elf` from the mtd3 squashfs of firmware V.2.45.1.2. It is MIPS32 little-endian,
non-PIC, with no symbol table. Addresses are virtual addresses. Names come from strings and
log messages in the binary.

Code space for the larger patches comes from two console command handlers that only run
on the PHILIPS brand profile: `ENTERACTIVESTANDBY` (0xabbe24–0xabbf54) and
`EXITACTIVESTANDBY` (0xabbf54–0xabc084). The handlers become `jr ra` and the rest of each
handler holds the new code. A few global words live in the page slack between the end of
`.bss` (0x16033b4) and the heap start (0x1604000):

| address | use |
|---|---|
| 0x1603fec | timestamp (ms) of leaving standby (patch 9) |
| 0x1603ff0 | "mains power-on → quick standby" one-shot flag (patch 7) |
| 0x1603ff4 | backlight block state (patch 8) |
| 0x1603ff8 | backlight block deadline (patch 8) |

## 1 – CEC "remote will control …" popup
`AutoMessagePrompt` sets a 3000 ms default timeout (field 0x221c). The call at 0xac5d04
to the dialog's `exec` (0xddd114) goes through a 3-word cave (default 0xab7c24) that stores
`--cec-ms` into the field first.

## 2 – Quick Standby always allowed
The config getter `QuickStandby/MenuControl` (0xcea4a8) becomes `return 1`.

## 3 – Quick Standby menu item
In the *Other settings* item builder, the visibility branch for `QUICK_STANDBY`
(`beqz v0` at 0xb1a850) is replaced by a `nop`.

## 4 – Version
`lui v0,0x022d; addiu v0,v0,0x0102` (V.2.45.1.2) at 0x4da13c: the low byte becomes `--ver`.

## 5 – HDMI-control hint
The `HINT_HDMI_CONTROL` popup called `setTimeoutSec(15)`. The `jal` at 0xaf908c now jumps
past the multiply inside that function, and its delay slot loads `--cec-ms` directly.

## 6 – Power Up Mode after a power cut
`ICE_LowPowerModeForceStandby` (0x4cd3fc) returned "power on" whenever the
`fti_completed` flag in `/conf/power_up_params.bin` was not 1. That flag gets reset by
`RestoreDefaultPowerUpParams`. The check (`bne` at 0x4cd560) is removed.

## 7/8 – Quick standby after mains power-on, dark
`main()` calls `ICE_LowPowerModeForceStandby` at 0x52048c. This call now goes through a
wrapper. When the result is "standby" and the exit type (global 0x14aa028) is 0, meaning a
mains power-on, the wrapper sets the flag and returns "boot normally".

At the end of `MainWindow` init (0xade420), when the flag is set, the code creates a
`KeyEvent(0x21f)` (POWER) and posts it to the UI event queue. The application then enters
quick standby exactly as if the remote had been pressed.

To avoid a visible flash of the UI, the panel/backlight enable function (0x5056c8,
`a0` = on/off) is hooked:

- **block = 1:** "on" requests are ignored from early boot.
- **block = 2:** after the POWER event, "on" is still ignored until the first "off" (standby
  reached) or a 10 s deadline.

## 9 – No main menu after leaving standby
`StandbyController::setDeviceStandbyStatus` (0xcf3554) records the time when it is called
with `0`. The MainWindow MENU handler (0xadc29c) returns "handled" without doing anything
for `--nomenu-ms` (default 5000) after that moment. Later presses of MENU work normally.

After a cold boot from deep standby (quick standby off) there is no such moment yet
(timestamp 0), and the app opens the menu about 15.5 s after boot. While the timestamp is
0, MENU is ignored until `--nomenu-boot-ms` (default 25000) ms since boot
(`MsOS_GetSystemTime`).

## 10 – Faster HDMI picture after a cold start (`--fast-hdmi`, experimental)
`ICE_VideoSelectSource` drops HPD and DDC of the HDMI port (`set_hpd(0, port)` at 0x52e2d8,
called from 0x581644) before it switches to that port. The matching enable in
`ICE_VideoStart` waits until HPD has been low for at least 520 ms and then another 100 ms.
After that, the source device has to redo EDID, HDCP and its output setup.

During boot, `mapi_HardwareInit` has already done the same cut on all ports about 6 s
earlier, so the cut from the first source selection after boot is redundant. The call goes
through a small cave that skips only that first disable (flag at 0x1603fe8). Every later
source switch behaves as in stock firmware.

## 11 – Settings DB flush deferred after boot (`--defer-db-backup MS`, experimental)
The live settings database is `/tmp/settingsDB.db`, in RAM. A background thread (0x93efb4)
wakes every 50 ms. When a dirty flag is set, it copies the whole DB (about 320 KB) to JFFS2
on the SPI flash (`/conf/sqlite_db/settingsDBBackup.db`) with the sqlite backup API.

Boot writes a few settings, so this full copy runs twice while `aurora.elf` is still
demand-paging from the same flash chip. Flash program/erase cycles and JFFS2 compression
compete with the boot.

The patch replaces the dirty-flag check (0x93efd4) with a cave that reports "clean" until
`MS` ms after boot. The flag itself stays set, so the DB is flushed as soon as the window
ends. A setting changed inside the window and followed by a power cut inside the window
is lost.

The cave lives in the factory serial-console handler `CONTRASTDOWN` (0xabc1a4–0xabc48c),
which becomes `jr ra`. Patch 12 uses the same periodic hook.

## 12 – Automatic quick standby after CEC is up (`--qs-delay MS`, experimental)
Patch 7/8 posts the POWER key at the end of MainWindow init. At that moment the CEC stack is
not fully running yet, so it never learns that the TV went to standby. The first
`<Image View On>` from a source after a mains cut is then lost, and the remote of the source
has to be pressed twice. Once the TV has been on and off by itself, CEC wakes it on the first
press.

With `--qs-delay MS`, MainWindow init only arms a timer at 0x1603fe4 (now + `MS`). The
periodic hook of the DB backup thread (patch 11 site, every 50 ms) posts the POWER key when
the timer expires. It also starts the backlight deadline used by patch 8. The screen stays
dark meanwhile, though sound from the source may be heard for a moment.

If the TV enters standby while the key is still pending (someone pressed POWER on the dark
screen), `setDeviceStandbyStatus` cancels it and lifts the backlight block, so the next
wake-up is normal. This guard needs patch 9 (on by default).

## 13 – Quick standby for a limited time (`--qs-hours H`, experimental)
In quick standby the set draws about 5 W, because the SoC, scaler, HDMI receiver and tuner
keep running. `ICE_HardwareActiveStandby` only switches off the panel and backlight and
mutes the amplifier. In deep standby only the PM microcontroller stays powered.

`StandbyController::enterStandbyMode` (0xcf30d4) reads the Quick Standby setting at
0xcf3124. In quick standby it then arms its wake-up timer (`setWakeupTimer` 0xcf3038,
seconds in `this+0xe4`). When the timer fires, the controller goes through its STANDBY state
(0xcf7984, `calculateWakeupTime`) and calls `enterStandbyMode` again. The firmware uses
this round trip for its overnight update and channel searches.

The patch hooks both places:

- **0xcf3124:** the setting reads as "on" only until H hours after the quick standby began.
  The start time is kept at 0x1603fe0.
- **0xcf309c:** the timer is shortened to the time left, so the re-check happens at H hours.

After H hours the stock deep-standby branch runs, as if Quick Standby were switched off in
the menu. Waking up (`setDeviceStandbyStatus(0)`, the patch 9 hook) clears the start time.
Needs patch 9.

The factory console (UART) has commands for measuring what else draws power in quick
standby:

- `Panel 0/1`
- `amp_mute 0/1`
- `set_usb_enable 0/1`
- `ci_power_off` / `ci_power_on`
- `gpio_get N`

## 14 – No menu-language item (`--no-lang-menu`)
The Language dialog builder (0xb0d264) loops `s7 = 0..12`. Item 0 is the menu language
(`LANGUAGE_HEADING_SYSTEM`); items 1–12 are the audio, subtitle and teletext languages.
Both paths that build item 0 now jump to the loop increment (`j 0xb0df64` at 0xb0d318;
the `beqz` at 0xb0d330 is retargeted to it). The other items stay.

## 15 – Set Stream Path not queued behind the boot poll (`--cec-fast-poll`)
The ecl CEC thread (0x809890) serves one FIFO (push 0xa44ef8). A poll request for LA 0xf
("poll all") is expanded into single polls of LA 1..14 at the queue tail (loop at 0x80994c).
Each poll waits about 65 ms for the NACK and then sleeps 50 ms (0x809988). The Routing
Change / `<Set Stream Path>` that the HDMI source selection queues right afterwards waited
about 1.6 s, and the source only wakes up after it arrives.

The expansion now polls LA 1..5 only (`addiu s4,zero,5` at 0x809950). The TV then polls
every still unknown LA one by one anyway, so LA 6–14 are still found. The sleep after a
poll is now 20 ms. Measured from `<Request Active Source>`: `<Set Stream Path>` +1.79 s →
+0.54 s, video shown 1.35 s sooner (TV's own "ZAPPING TIME VIDEO SHOW END" 15241 → 13890 ms).

## L – Language profile trimmed (`build.sh --langs`, `tools/trim_langprofile.py`)
`/vendor/mb140_langprofile.bin` (1 777 046 B) is an `EFSL` profile container. Its type-4 entry
"Dictionary" holds the UI strings for 38 languages:

- a header with nlang = 38 and nstr = 1662, then a `(hash, offset)` table;
- a block of language codes (3 × 38 strings);
- 1662 records, each made of 38 NUL-terminated strings, one per language. Column 0 is
  `eng` and column 5 is `cze`.

During boot `getProfile` (0x4f370c) reads and parses the file twice, with no cache. The
two dictionaries are built by 0xe284f4 (UI) and 0xcb15c0 (Novo), both via 0xee6a50. In the
UART log this takes about 1.6 s.

The two builds are not merged into one shared object. The UI dictionary is deleted and
rebuilt on every language change (0xe2882c), while the Novo one stays alive, so a shared
object would be freed while still in use.

Instead the tool empties every column except the kept languages. The record and language
counts stay the same, so the app's indexing is unchanged. The size fields and the offsets
of the container entries after the blob are adjusted. With `eng,cze` the file shrinks to
157 872 B. A record with no text in any kept language is left as it is. The dictionary constructor (0xee6a50) copies the English string (column 0) whenever the
string in the selected language is empty. So with `--langs eng` every menu language shows English.

## UI theme (`ui/build_ui.py`)
`dynamic_ui/dali_img.bin` is a concatenation of 512 PNG/GIF files. `dali_img.txt` is the
index:

- First line: the count.
- Each following line: `<frames> <name> <hash> <w> <h> <size> <flag>`.

The hash only depends on the name, so the theme keeps names, order and dimensions and
rewrites only the size column.

- Neutral pixels are mapped by luminance to a graphite palette.
- Cyan and red accents become bamboo green.
- The large backgrounds are blurred to remove the glossy rays.
- Brand logos and red "record" icons stay untouched.
- GIF animations get only their colour tables patched, so frames and timing are unchanged.
- The Home/Store/My-menu icons, the dialog icons, Settings/Sources/Live-TV and the welcome
  screen are drawn from scratch by `ui/art.py` and `ui/art2.py`.

The fonts (`dali_font_*`) and the layouts (`dali_svg.*`) are not modified.
