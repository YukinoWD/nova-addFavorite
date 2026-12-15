# Troubleshooting

[Home](../README.md) · [First-time installation](installation-first-time.md) · [Using NOVA](using-nova.md) · [Features](features.md) · [Webcam](webcam.md) · **Troubleshooting**

## NOVA does not appear when I switch on

- Is `GX80LDR.BIN` at the **top level** of the card, next to `DCIM` – not inside a folder like `NOVA-1.0.0\`?
- Is the name exactly `GX80LDR.BIN`? Some computers hide extensions, so it may really be `GX80LDR.BIN.bin`.
- Were you holding **DISP.** while switching on? That skips NOVA for one start.
- Is *Interface > Start-up indicator* set to *Off*? Then NOVA starts silently – hold MENU/SET to check.
- Run `python nova_card.py status <card>`: it reports missing or damaged files. Reinstall if it does.
- NOVA only works on a camera that was **prepared once** – see the [first-time installation](installation-first-time.md).
- NOVA must match your camera's **firmware version** (MENU > Setup > Version Disp.). A NOVA built for another version
  stays switched off on purpose.

## NOVA was skipped after a failed start

If a start with NOVA does not finish – the camera froze, or the battery was pulled – the **next** start skips NOVA,
so the camera starts normally. This is a safety feature.

- In that skipped start NOVA does not run at all, so it reads no settings and the camera comes up in its own state.
  `NOVA.SAV` is not touched: switch off and on again and every setting is back. NOVA says so when it starts:
  *"NOVA skipped the last start: settings were not read then, now loaded"*.
- If it keeps happening, reinstall with `nova_card.py install`, then reset the settings (*Tools > Reset NOVA settings*,
  or delete `NOVA.SAV` on the computer).
- Please report it, with the NOVA version (`nova_card.py status`) and what you did just before.

## My settings are back to the defaults

NOVA keeps the settings in one fixed-size file on the card, `NOVA.SAV`, which holds two complete copies (records).
A save overwrites the copy that is NOT the current one in place: the file is never deleted, truncated or resized, so
a power cut while saving can cost the last change but never both copies. Your photos are never involved.

- *"Backup used"* – one record was damaged or torn by a power cut; the other one was used. Nothing is lost beyond
  the very last change, and the next save writes a fresh record over the damaged one.
- *"NOVA.CFG damaged"* – both records were unreadable, so NOVA started with the defaults and keeps `NOVA.SAV` on the
  card so the cause can still be looked at; copy it off before you change a setting (which overwrites the older
  record). The message appears on the screen right after the *NOVA ready* chip. *Menu > Tools > NOVA settings* then
  reads *"Defaults: the settings file was damaged"*.
- *Menu > Tools > NOVA settings* shows what is on the card, with the generation (`gen`) it came from. *Reset NOVA
  settings* writes the defaults as a newer generation (it does not delete the file; the other record stays as the
  previous copy until the next save). If the card is busy at that moment (for example while recording) the reset
  finishes on its own once the camera is ready again.
- Updating from an older NOVA: an existing `NOVA.CFG` / `NOVA.NEW` pair is read once, and the next save creates
  `NOVA.SAV` (the old files are left untouched and are ignored from then on).

## NOVA is in English although I chose another language

- `NOVALANG.BIN` must be on the card (top level).
- *Interface > Language* = *Auto* follows the camera. If the camera's language is not translated yet, NOVA shows
  English. Pick a language by hand.

## A video mode will not switch on

NOVA explains the reason in a short message. The usual ones:

- **Open gate** needs *Rec Quality* = 4K 24p and *Aspect Ratio* = 4:3, and does not work with 4K Photo.
- **4K 24p** needs *Rec Quality* = 4K 24p first; the full-width variants need *Aspect Ratio* 16:9.
- Open gate, 4K 24p and hidden quality cannot be combined.
- Nothing can be switched while recording, or without MP4.
- **Synchro Scan** works in Creative Video mode (S or M).

## Recording stops, or the high-bitrate modes fail

The card is probably too slow. Use a **V60 or faster** card from a reputable brand, formatted **in the camera**, not
almost full, and not a counterfeit (fake cards report more speed and space than they have).

## My own LUT is not listed

- The folder must be called `LUTS`, at the top level of the card.
- File names must be short: up to 8 characters plus `.CUB` (the camera cannot list long names).
- The file must be a standard 3D `.cube` LUT (2 to 65 points per side).

## `nova_card.py` says the folder "does not look like a camera SD card"

Point it at the card's top folder (`E:\`, `/Volumes/LUMIX`, …). On a brand-new card take one photo first so the
`DCIM` folder exists, or add `--force` if you are sure.

## I want my camera back exactly as before

To switch NOVA off for now, take the card out or delete `GX80LDR.BIN`. To put Panasonic's firmware back for good, open
the installer and choose **Remove NOVA**: see [Removing NOVA](installation-first-time.md#removing-nova).

## The installer or NOVA Webcam cannot find my camera

- On a stock (non-region-unlocked) camera, Panasonic hides the `04da:2370` USB interface on normal starts. You must
  either:
  - start the camera in **temporary service mode**: switch it **off**, turn the mode dial to **P**, hold **PLAYBACK +
    AF/AE LOCK + RIGHT arrow**, and switch it **on** while holding them; **or**
  - do the one-time **[region unlock](region-unlock.md)** *(strongly recommended)* so `04da:2370` is always available
    on normal starts – this avoids repeating the button combo during installation, troubleshooting, and **NOVA Webcam**
    sessions.
- Plug the USB cable **straight into the computer** (not a hub) with the mode dial on **P** (or any shooting mode for
  NOVA Webcam).
- **Windows:** the camera needs the **WinUSB** driver once: install [Zadig](https://zadig.akeo.ie/), pick the device
  **04DA 2370** (*Options > List All Devices*) and install **WinUSB** for it.
- **Linux:** press **Allow** when the installer asks for USB access (it installs one small udev rule). If you pressed
  *Not now*, start the installer again.
- **macOS:** nothing to install. If the camera stops answering, unplug the cable and plug it in again.
- If it said **"The camera stopped answering"**, unplug the USB cable, plug it in again and press *Try again*. Taking
  the cable out while the installer was only reading is harmless.

## The installer cannot find my SD card

- The card must be in the **computer** (card reader), not in the camera, at the steps that say so.
- It must have been **formatted in the camera** with one photo taken (the installer needs the `DCIM` folder).
- The installer lists only cards: volumes with a `DCIM` folder that are not ordinary disks (NTFS, ext4 and similar are
  never offered). Press **Refresh the list** after inserting the card.
- **Linux:** if your desktop does not mount cards by itself, the installer mounts it for you. If it still does not
  show, mount the card by hand once and press *Refresh the list*.

## The installer says it needs Panasonic's firmware file

It builds the update files from Panasonic's own firmware, which I cannot distribute directly. Download the file for
your version from [Panasonic's support page](http://panasonic.jp/support/global/cs/dsc/) (`GX80_V12.bin` for 1.2,
`GX80_V13.bin` for 1.3 — or `GX85_…` / `GX7M2…` if that is the file Panasonic offers for your body; the 1.3 download
is a `.zip` that works as it is), save it in **Downloads** and press
*Choose the file…* (or drop it on the window). The installer checks that it is exactly Panasonic's file; a different
or damaged file is refused.

## The camera does nothing when I press PLAYBACK

The camera only offers the update when the file on the card is named after **its own** body: a GX85 wants
`GX85_V13.bin`, a GX80 wants `GX80_V13.bin` (a GX7 Mark II wants `GX7M2V13.bin`). The installer writes the name that
matches the camera it read over USB; a file copied by hand can easily carry the wrong one, and then the camera ignores
it without any message.

- Check the name of the `.bin` in the card's top level against your body (`MENU > Setup > Version Disp.` shows it).
- Unplug the USB cable before pressing **PLAYBACK** — with the cable plugged in the camera sits in PC mode.
- Put the card in, take the battery out for 10 seconds, switch on with the mode dial on **P**, then press **PLAYBACK**
  once. Do not hold it down, and do not press any other button first.

## The log mentions gx80_... but my camera is a GX85

`gx80_v13_identical_v131_signed.bin` is the installer's **internal** signed package (one file, shared by all three
bodies). What the camera reads is the **name written to the card**: the log line `写入 GX85_V13.bin` is the one that
matters. If the card holds `GX80_V13.bin` on a GX85, the camera shows no update question at all.

Also check **which build you opened**: the window title must read `NOVA-WD-Installer v1.1` (or newer), and the log's
first lines must say `NOVA-WD-Installer 安装程序`. A folder called `NOVA-WD-ZH_1.0.1-...` is the older build.

## The installer stopped at "SD loader test"

After the second update the installer checks that the camera runs a test file from the SD card. If that check fails,
the firmware is installed, but the card did not have the file in a state the camera could read (this was seen once,
when a card was taken out of the computer without being ejected). The installer now repairs it by itself: it writes
the file again, checks the card after unmounting and mounting it, ejects it and asks for one more restart. If you see
this and it does not repair, send the log.

## The card step says the release has no GX80LDR.BIN

Only the **names** inside the archive are looked at: the release needs `GX80LDR.BIN`, and when that file is the small
dispatcher (2 KiB) it also needs `NOVA12.BIN` and/or `NOVA13.BIN`. Sizes, SHA-256 and `NOVA-MANIFEST.json` are not
checked — the camera reads the files and never the manifest, so a release that was repacked without regenerating its
manifest still goes on the card. If you see this message the archive really has no NOVA in it, or what you picked is not
a release (a payload-only build, for example). Unzip it and look.

## I closed the installer in the middle

Start it again. It looks at the camera first and continues from where the camera really is. If the firmware is
already installed it only finishes the card.

## macOS says the app cannot be opened

The app is not signed by Apple. Double-click **`Fix-macOS.command`** next to it once (it removes the download
quarantine and signs the app on your Mac), or right-click the app and choose *Open*.

## My photos have a strong green, blue or orange cast

Check the camera's **white balance**. A preset such as *Incandescent* left on from an earlier shot makes everything
under daylight or office lights look blue-green, and film looks cannot hide it. Set it to *Auto* and shoot again.

## Still stuck?

Open an issue on [GitHub Issues](https://github.com/frxncyyy/nova/issues) with your camera model, firmware version,
NOVA version and what you see.
