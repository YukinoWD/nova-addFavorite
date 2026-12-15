# Settings durability: why NOVA's settings can look wiped after a power-off or crash

Status: **replaced in v1.0.3 (main) / nova-WD-zh v1.0.4 (zh-cn) by the single-container `NOVA.SAV` design in §7**
(`developer/src/feat.c`, `fw.c`, `plat.h`). The P1 two-file rotating slots described below (§4, `NOVA.CFG` /
`NOVA.NEW`, v3) are superseded: they still worked when both files stayed intact, but every save removed and
re-created a file, so one power cut could invalidate both directory entries. The write gates (§3.1) are still
unchanged; P0-a, P0-b, P0-c and the P3 tests remain open. Sections 2–6 are kept as the analysis that led to §7,
and their line numbers point into the pre-P1 tree.

*What P1 changed, in short (superseded by §7):* `NOVA.CFG` and `NOVA.NEW` are two rotating slots with a 36-byte header
`# NOVA v3 gen=<8 hex> sum=<8 hex>` (FNV-1a over everything behind the header). A save writes the slot that is **not**
current and never deletes anything; a load reads both headers and takes the higher valid generation. `cfg_valid()` now
rejects a file whose sum does not match, so a flipped byte is an explicit rejection instead of per-key silent defaults.
v2 files from older NOVA versions are still read (generation 0) and are rewritten as v3 on the first save.
The dirty hash (`as_seen`/`as_written`) covers the body only — with the generation inside the hashed text every tick
would look changed and NOVA would write the card every 500 ms.

*Messages:* a skipped start says on the next start that settings were not read then and are loaded now; a load that had
to fall back says which copy was used; a load with both copies unreadable says the defaults are in use and the files are
kept. The Info line shows the generation. `docs/troubleshooting.md` has both cases.

*Not done, on purpose:* P0-a/P0-b (write while a menu is open), P0-c, the P3 power-cut injection tests (the emulator
needs `unicorn` and the decrypted firmware images; also see the size note below — the `test` flavour does not link).

*Image budget:* the P1 change added ~1.2 KiB; `NOVA.BIN` now ends exactly at the 0x90a800 limit of `nova.ld`
(`_end 0090a800`, `.bss` included). There is **no** room left in that image — the next byte added breaks the release
link. The `test` flavour (`-DNOVA_TEST`) already failed to link at the same ASSERT **before** this change, so the
emulator regression could not be run for it either.

## 1. Where the settings actually live

| Store | Path | Written by | Crash-safe today |
|---|---|---|---|
| NOVA's own settings | `a:\NOVA.SAV` (v4; legacy `NOVA.CFG` / `NOVA.NEW` read only until the first save) | `feat.c` autosave | **yes** — two fixed records overwritten in place, see §7 |
| Camera settings backup | `a:\NOVACSnn.BIN` | `g9_camset.c` (`g9cs_save`) | **no** — single file, truncate-write |
| Camera's own settings | camera flash, written by the camera at power-off | camera firmware | outside NOVA's control |
| Installer progress | `<data>/state/progress.json` | `installer/gx80inst/state.py` | yes (`os.replace`) |
| Installer / webcam desktop settings | — | — | N/A: the Avalonia apps persist nothing; their state is RAM only |

So "the stored settings were cleared" can only mean the first two rows. The desktop apps are not a factor.

## 2. The save path before v1.0.3 (historical)

`feat_autosave_tick()` (`feat.c:1288`) runs from NOVA's task every ≥500 ms:

1. serialise all keys into `nova_scratch`, FNV-hash them;
2. if the hash equals the last written hash, do nothing;
3. otherwise wait for the debounce — `now - as_change_t < 2000` (`feat.c:1299`);
4. then require a *safe moment* (`cfg_write_safe_now`, `feat.c:1278`):

```c
if (open) return 0;                                   /* no write while a NOVA menu is open (b26) */
if (s9_native_active() || p_recording() || p_peek32(0x01d6dbd4) != 1) return 0;
if (as_key_t && p_ticks() - as_key_t < 4000) return 0; /* shutter within 4 s */
return 1;
```

and `p_file_write()` itself is additionally gated by `nova_fs_ok()` (`fw.c:121`), which returns 0 while
recording, for 2 s after a recording ends (`FS_QUIET_MS`), and for 4 s after a card is inserted
(`CARD_SETTLE_MS`).

5. the write is three steps (`cfg_write_now`, `feat.c:1269`):

```c
write_verified(NEW_PATH, buf, n);   /* 1. shadow copy            */
write_verified(CFG_PATH, buf, n);   /* 2. the real file          */
p_file_remove(NEW_PATH);            /* 3. shadow removed         */
```

`p_file_write()` itself is `fs_open(path, 1, 1)` → `fs_write` → `fs_close` (`fw.c:121`), i.e. **truncate in
place**, and there is **no sync/flush call anywhere**. `write_verified()` reads the file back through the
same filesystem cache, so it proves the bytes are in the cache — not that they reached the card.

## 3. Failure modes

### 3.1 A change is never written (most common)

The change lives only in the `cfg` struct in RAM until all of the above gates pass. Shut the camera off, or
let it crash, inside that window and the change is gone — the next start loads the previous values. Cases:

- change a setting and power off within 2 s;
- change a setting **inside a NOVA menu** and power off — `if (open) return 0` (`feat.c:1283`) means nothing is
  written until the menu closes. The "save at menu close" path (`as_force`, `feat.c:1292`) does work: closing the
  menu is SET / Fn2 / DISP, none of which is `K_HALF` (0x01), and `as_key_t` is only set by
  `nova_raw_keys() & 0x03` (`feat.c:1290`, `plat.h:44`) — the shutter half press. So the forced write goes out
  on the next 500 ms tick once the plain shooting screen is back (`p_peek32(0x01d6dbd4) == 1`), i.e. after about
  0.5–1 s. The real hole is the other half of the scenario: change a setting and power off **with the menu still
  open**, which is exactly what b23 fixed and b26 reopened (see `feat.c:1280`). That regression is currently
  unguarded: `test/boot/emu_cfgrt.py` R3 still asserts the b23 behaviour ("saved after 4 s with the menu open")
  and therefore fails against this code — the guard rotted when b26 landed, because the boot tests are run by
  hand and `TESTPLAN.md` only names `emu_boot.py`.
- change a setting while recording, or within 4 s of a shutter press, then power off.
- change a setting in a skipped or safe start — `feat_autosave_tick` returns immediately (`!nova_running()`).

Severity: high, and it is what users actually report. No file is damaged; the old file is simply still there.

### 3.2 A crash skips the next start (looks wiped, data intact)

If the previous start never wrote `ready` to `a:\NOVA.RUN`, `boot_marker()` returns 1 and the next start is
`NB_SKIPPED` (`fw.c:495-503`): no hook, no patch, and **`feat_load()` / `feat_boot_apply()` never run**,
because `nova_bringup()` is not called. NOVA's task then idles on the PC mailbox (`fw.c:504`).

The camera boots in its stock state, so the user sees stock settings and concludes the settings were wiped.
`NOVA.CFG` is untouched and the *following* start restores everything. b19 already shortened the false-skip
window (`UP_SETTLE_MS` 2 s, `fw.c:441`); a genuine crash during bring-up still costs exactly one skip by
design.

Severity: medium (confusion, not data loss). Worth a user-facing explanation, not a code change.

### 3.3 Power cut during the truncate-write

Step 2 truncates `NOVA.CFG` before writing it. A power cut mid-write leaves a partial file; `cfg_valid()`
(correctly) rejects it and `feat_load()` falls back to `NOVA.NEW`, which is still complete — that part of the
design is sound.

The hole is step 3: `NOVA.NEW` is deleted as soon as the *cache* read-back matches. If the card has not
actually persisted `NOVA.CFG` at that instant, a power cut now leaves an empty/short `NOVA.CFG` and **no
shadow file** → both slots invalid → `feat_load()` returns -1 → every setting falls back to defaults.

This is not theoretical: `developer/INSTALLER.md:321` records the same failure on the PC side — data flushed,
directory entry not, the file survived as `GX80LDR.BIN.novatmp`.

Severity: high when it happens, but rare (needs a power cut in a few-hundred-ms window).

### 3.4 Validation is too weak

`cfg_valid()` (`feat.c:1344`) only checks the `# NOVA settings v2` prefix and that the buffer ends with
`end\n`. There is no checksum over the content, so a file that keeps `end\n` but has a flipped byte or a
stale tail parses as valid; each out-of-range key then silently falls back to its default. The result looks
like "some of my settings were cleared".

### 3.5 `NOVACSnn.BIN` has no shadow copy

`g9cs_save()` (`g9_camset.c:168-179`) truncates a single file, writes, reads back. A power cut mid-write
leaves it invalid; on the next boot `g9cs_init()` fails and `cs_auto_tick` disables saving for the rest of the
session (`cs_ok != 0`), so the settings backup stops updating and a restore becomes impossible.

## 4. Safeguards

The ordering is by value per risk. P1 is the one that removes the destructive case; P0 is the one that fixes
the frequent complaint.

### P1 — two rotating slots with a generation number and a checksum

This removes §3.3 and tightens §3.4, and it needs no filesystem features NOVA does not already use.

Stop deleting the shadow file. Treat `NOVA.CFG` and `NOVA.NEW` as two slots that alternate, each carrying a
generation and a checksum. At any moment at least one slot is a complete, previously-verified copy; a power
cut can only cost you the newest save, never all of them.

Header (fixed 56 bytes so offsets are stable), body, then `end\n`:

```
# NOVA settings v3 gen=17 sum=8f3a1c02                         \n
guide...=...
end\n
```

- `sum` is FNV-1a over the bytes after the 56-byte header (reuse `fnv()`, `feat.c:1235`; no CRC table needed).
- `cfg_valid()` becomes: header matches, `sum` matches, last non-space byte is `end\n`.
- `cfg_parse()` already skips every line whose first byte is `#`, so the extra header line is inert.
- Load: read both slots, keep the valid one with the **higher `gen`**; `cfg_gen = max(gen)`.
- Save: `cfg_gen++`, write the slot that is *not* current, verify, then switch `cfg_slot_cur`. Never delete.

```c
static int cfg_write_now(void)
{
    char *buf = nova_scratch;
    cfg_gen++;
    int n = cfg_serialize(buf, cfg_gen);
    const char *dst = cfg_slot_cur == 0 ? NEW_PATH : CFG_PATH;   /* the other slot */
    int r = write_verified(dst, buf, n);
    if (r) { cfg_stats[1]++; return r; }
    cfg_slot_cur ^= 1;
    as_written = fnv(buf, n);
    cfg_stats[0]++;
    return 0;
}
```

Acceptance: with a power cut injected after step 1 and after step 2 of every save, the next boot loads the
previous generation instead of defaults.

### P0 — close the write window

- **P0-a (low risk, do first):** debounce `2000` → `1000` ms (`feat.c:1299`), and flush a pending change when
  the menu *opens* (shooting screen, not recording, no shutter — a safe moment, and it happens before the menu
  owns the screen).
- **P0-b (needs device verification):** allow the autosave while a NOVA menu is open once no key has been
  pressed for ≥6 s, guarded by the existing step telemetry (`nova_step_max[1]`, `feat.c:1454`). This is what
  b23 did and b26 reverted because menus froze (b25); re-introduce it only with a measured before/after of
  `nova_step_max[1]` on the camera and with `cfg_stats[3]` visible over USB, so a regression is caught.
- **P0-c:** make `feat_save()` ("Save now") report the truth: if it cannot write now, say so and keep the
  change dirty; do not promise a write that the gates may still refuse.
- **P0-d:** document, in `docs/troubleshooting.md`, that a crash costs exactly one skipped start and that the
  settings come back on the next one. This is the honest fix for §3.2 and costs nothing.

### P2 — tell the user, and keep the evidence

- On load, if a fallback or a rejection happened, note the slot and generation actually used
  (`"NOVA.CFG damaged: restored generation 16"` instead of the current generic note at `feat.c:1450`).
- Rename an invalid slot to `NOVA.BAD` instead of leaving it in place to be overwritten by the next save, so a
  support case can still inspect it.

### P3 — tests

- `developer/test/boot/emu_boot.py`: add power-cut injection at each write step (truncate the target slot to
  0 / to half, then `fresh_boot`) and assert "settings equal the previous generation, never defaults".
- `developer/test/boot/emu_cfgrt.py`: add R4 — change a setting with the menu open and power off immediately
  (R3 currently waits 4 s), once P0-b exists.
- Scenario G: assert that the start *after* a skipped one still has the settings, so §3.2 cannot regress into
  real data loss.

## 5. Rollout

1. P1 + P0-a + P3 injection tests — no behaviour change for the user, removes the destructive case.
2. P0-c, P2 — user-visible messaging.
3. P0-b — only after `nova_step_max[1]` and `cfg_stats[3]` are measured on a real camera.

## 6. Open questions

- Does the firmware filesystem offer a sync/flush or a rename? **Answered: no.** `sdk/gx80.h` declares exactly
  `fs_open` (0x31777c), `fs_read` (0x317888), `fs_write` (0x3178c6), `fs_close` (0x31787a); `fs_remove`
  (0x2da8a6) is exported separately in `fw.c`. There is no flush and no rename, so `write TMP → verify → rename`
  is not available and the two-slot design is the correct one. The missing flush stops mattering there, because
  the slot that is not being written is always durable.
- `NOVA_SCRATCH` is 6144 bytes (`feat.h:73`); the current file is well under 2 KB, so the extra 56-byte header
  and the second serialisation in `feat_autosave_tick` do not need a second buffer.
- Should `NOVACSnn.BIN` get the same two-slot treatment? It is smaller and less frequently written; a second
  file with a generation number would close §3.5 with the same pattern.

## 7. Implemented v1.0.3: single-container `NOVA.SAV` (v4)

The filesystem has no flush and no rename. The previous design still changed the card on every save: it deleted
the target file (`p_file_remove`) and created a new, variable-length one. A power cut during that metadata work
could damage both copies at once, which is exactly the "settings file damaged after a power-off" report.

`NOVA.SAV` is now **one fixed 12288-byte file** on the card, created once and never deleted, truncated or resized:

```
offset 0      record A (6144 bytes): 49-byte header + body + zero padding
offset 6144   record B (6144 bytes): 49-byte header + body + zero padding
header: "# NOVA v4 gen=xxxxxxxx len=xxxxxxxx crc=xxxxxxxx\n"
body:   the same human-readable text as before ("# NOVA ver2\n" ... "end\n"); len = body length; crc = CRC-32
```

- **Save** (`cfg_write_now`): builds the new record with `cfg_gen + 1`, writes it at the offset of the record that
  is **not** current (`p_file_update`: `fs_open(path, 2, 2)` existing read/write, seek to offset, `fs_write` 6144
  bytes; no create/truncate/remove), then reads the record back in 128-byte chunks (`cfg_verify`). Only after that
  does it mark the new generation current. If the container is missing (first start or migration), `p_file_update`
  creates it once with both records seeded with the same content.
- **Load** (`feat_load`): reads both 49-byte headers, validates header/length/`\nend\n`/CRC of the higher
  generation first, falls back to the other record if it is invalid (sets `cfg_bad_mask`, note "Backup used").
  Only if both records are invalid is `cfg_load_result = -1` ("NOVA.CFG damaged") and the defaults are used; the
  file is kept. If `NOVA.SAV` does not exist, the old `NOVA.CFG` / `NOVA.NEW` (v3 / v2) are read once for
  migration (`cfg_load_legacy`), never rewritten, and the next save creates `NOVA.SAV`.
- **Reset** (`reset_files`): writes a default record with `cfg_gen + 1` into record A and verifies it, so the old
  record stays as a valid older copy until the next save; the container is not deleted. If the card is busy
  (`nova_fs_ok() == 0`), `reset_pend` retries from `feat_autosave_tick` once the card is available again.
- **`NOVA.RUN`**: `boot_mark()` now also uses a fixed 16-byte record at offset 0 of a 32-byte file through
  `p_file_update`, so the crash-loop marker no longer deletes/re-creates a file on every start either.
- **Size**: all new/changed configuration functions carry `__attribute__((minsize))` (clang's per-function `-Os`)
  so the release image still ends exactly at `_end 0x90a800` (main has zero headroom).
- **Verification**: host test `developer/host/simtest.c` (`!sav`) covers: first save creates 12288 bytes with two
  identical records; alternating saves stay 12288 bytes with increasing generations; a torn newest record falls
  back to the previous generation; both torn -> defaults and next save recovers; legacy v3 migration; reset writes
  a newer-generation default record without deleting the file. It passed with `sav: 0 failed`.
