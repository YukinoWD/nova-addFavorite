"""Prepare the SD card (in the computer's card reader) for each camera-side step, and verify the copy.

Card layouts reproduce the owner's flashes (GX80_MOD_STATUS.md): the package alone in the card root as
GX80_V12.bin (flashes 1 and 2: "altri file in hold/"), plus the test GX80LDR.BIN for the loader flash (flash 3).
Card helpers (DCIM check, case-insensitive names, fsync'd writes) are reused from dist/nova_card.py.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from . import EXIT_START, EXIT_VERIFY, EXIT_WRITE, InstallerError, paths
from .package import package_path, sha_file, verify_package
from .targets import Targets, card_file_name

HOLD_DIR = "GX80HOLD"
LOADER_FILE = "GX80LDR.BIN"
LUTS_DIR = "LUTS"
# The names a NOVA release must carry for the card to be bootable. Only names are checked (see nova_release_files).
NOVA_LOADER = "GX80LDR.BIN"
NOVA_PAYLOADS = ("NOVA12.BIN", "NOVA13.BIN")
NOVA_MANIFEST = "NOVA-MANIFEST.JSON"


def _nova_card():
    # nova_card.py, the project's release tool (used unchanged): next to the engine in the app; in a checkout it is
    # in dist/ (maintainer's tree) or tools/release/ (the NOVA repository)
    for d in (str(paths.INSTALLER_DIR), str(paths.DIST_DIR), str(paths.INSTALLER_DIR.parent / "tools" / "release")):
        if d not in sys.path:
            sys.path.append(d)
    import nova_card
    return nova_card


def test_payload(prof: dict) -> bytes:
    tp = prof["test_payload"]
    data = (paths.repo_root() / tp["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != tp["sha256"]:
        raise InstallerError(f"test payload {tp['path']} does not match its expected SHA-256", EXIT_VERIFY)
    return data


def plan_files(t: Targets, prof: dict, purpose: str, model: Optional[str] = None) -> tuple[list, list]:
    """Returns (writes, None). writes = [(card name, description, bytes-or-path, sha256, package name or None)].

    `model` (the name read from the camera, e.g. DMC-GX85) picks the file name the camera looks for; without it the
    profile's default (GX80) is used."""
    writes = []
    if purpose.startswith("flash:") or purpose == "restore":
        name = prof["restore_package"] if purpose == "restore" else purpose.split(":", 1)[1]
        p = prof["packages"][name]
        writes.append((card_file_name(prof, model), f"package '{name}'", package_path(prof, name), p["sha256"], name))
        if purpose != "restore" and p["result_state"] == "installed":
            writes.append((LOADER_FILE, "test payload (loader/payload_a.bin)", test_payload(prof),
                           prof["test_payload"]["sha256"], None))
    elif purpose == "loader-test":      # repair: only the test file the camera's SD loader runs at power-on
        writes.append((LOADER_FILE, "test payload (loader/payload_a.bin)", test_payload(prof),
                       prof["test_payload"]["sha256"], None))
    elif purpose != "final":
        raise InstallerError(f"unknown card purpose {purpose!r}")
    return writes, None


MIN_FREE_MARGIN = 16 * 1024 * 1024


def candidate_roots(system: Optional[str] = None, user: Optional[str] = None,
                    exists=os.path.isdir, listdir=os.listdir) -> list[Path]:
    """Where removable cards appear on each operating system (no device access: directory listings only)."""
    import platform
    system = system or platform.system()
    out: list = []
    if system == "Windows":
        from pathlib import PureWindowsPath
        return [PureWindowsPath(f"{c}:\\") for c in "DEFGHIJKLMNOPQRSTUVWXYZ" if exists(f"{c}:\\")]
    user = user or os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    bases = ["/Volumes"] if system == "Darwin" else [f"/media/{user}", f"/run/media/{user}", "/media", "/mnt"]
    for b in bases:
        if not exists(b):
            continue
        try:
            names = sorted(listdir(b))
        except OSError:
            continue
        for n in names:
            p = os.path.join(b, n)
            if exists(p) and Path(p) not in out and not (system == "Darwin" and n == "Macintosh HD"):
                out.append(Path(p))
    return out


def has_dcim(card) -> bool:
    try:
        return any(e.name.upper() == "DCIM" and e.is_dir() for e in os.scandir(card))
    except OSError:
        return False


def find_cards(system: Optional[str] = None, roots=None) -> list[Path]:
    """Mounted folders that look like a camera card (a DCIM folder in the top level)."""
    roots = candidate_roots(system) if roots is None else roots
    return [Path(r) for r in roots if has_dcim(r)]


def unmounted_removables(lsblk_json: str) -> list[str]:
    """Device paths of removable FAT/exFAT volumes that are not mounted (the output of `lsblk -J`). Pure function."""
    import json
    try:
        devices = json.loads(lsblk_json).get("blockdevices", [])
    except (ValueError, AttributeError):
        return []
    found: list[str] = []

    def walk(node, removable=False):
        rm = node.get("rm")
        removable = removable or rm is True or str(rm) == "1"
        mounts = node.get("mountpoints")
        mounted = bool(node.get("mountpoint")) or any(m for m in (mounts or []) if m)
        if removable and node.get("fstype") in ("vfat", "exfat") and not mounted and node.get("path"):
            found.append(node["path"])
        for child in node.get("children") or []:
            walk(child, removable)

    for d in devices:
        walk(d)
    return found


def mount_removables(run=None, which=None) -> list[str]:
    """Linux: mount the camera's card when the desktop does not do it by itself (minimal desktops, window managers).
    Uses udisksctl, which needs no password for a local session. Returns the devices it mounted."""
    import platform
    import shutil
    import subprocess
    if platform.system() != "Linux":
        return []
    run = run or subprocess.run
    which = which or shutil.which
    if not which("lsblk") or not which("udisksctl"):
        return []
    try:
        out = run(["lsblk", "-J", "-p", "-o", "NAME,PATH,RM,FSTYPE,MOUNTPOINT,TYPE"], capture_output=True, text=True,
                  timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    mounted = []
    for dev in unmounted_removables(out.stdout or ""):
        try:
            r = run(["udisksctl", "mount", "-b", dev, "--no-user-interaction"], capture_output=True, text=True,
                    timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            mounted.append(dev)
    return mounted


# File systems of ordinary disks. A camera card is FAT32 or exFAT, so a volume with one of these is never offered.
DISK_FILESYSTEMS = {"ntfs", "ntfs3", "ntfs-3g", "ext2", "ext3", "ext4", "btrfs", "xfs", "zfs", "apfs", "hfs", "hfsplus",
                    "refs", "f2fs", "jfs", "reiserfs"}


def filesystem_of(path, system: Optional[str] = None, mounts_text: Optional[str] = None) -> Optional[str]:
    """Best effort name of the file system the folder is the root of (lower case), or None when unknown."""
    import platform
    system = system or platform.system()
    p = str(path)
    if system == "Windows":
        try:
            import ctypes
            name = ctypes.create_unicode_buffer(64)
            fs = ctypes.create_unicode_buffer(64)
            ok = ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(p), name, 64, None, None, None, fs, 64)
            return fs.value.lower() if ok else None
        except (AttributeError, OSError):
            return None
    if system == "Linux":
        try:
            text = mounts_text if mounts_text is not None else Path("/proc/mounts").read_text()
        except OSError:
            return None
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[1].replace("\\040", " ") == p:
                return parts[2].lower()
    return None


def describe_card(path, system: Optional[str] = None, mounts_text: Optional[str] = None,
                  photo_limit: int = 9999) -> dict:
    """What the user sees to recognise the card: name, size, free space, number of photos, where it is mounted."""
    p = Path(str(path))
    info = {"path": str(p), "name": p.name or str(p), "fs": filesystem_of(p, system, mounts_text),
            "total": None, "free": None, "photos": 0}
    try:
        u = shutil.disk_usage(p)
        info["total"], info["free"] = u.total, u.free
    except OSError:
        pass
    n = 0
    try:
        for dirpath, _dirs, files in os.walk(os.path.join(str(p), "DCIM")):
            n += sum(1 for f in files if not f.startswith("."))
            if n >= photo_limit:
                break
    except OSError:
        pass
    info["photos"] = n
    return info


def _size_text(n) -> str:
    if n is None:
        return "?"
    return f"{n / 1e9:.0f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


def card_label(info: dict) -> str:
    """One line for the drop-down: LUMIX: 58 GB card, 58 GB free, 3 photos (/run/media/me/LUMIX)."""
    photos = f"{info['photos']}{'+' if info['photos'] >= 9999 else ''} 张照片"
    fs = f"，{info['fs']}" if info.get("fs") else ""
    return (f"{info['name']}：{_size_text(info['total'])} 卡，剩余 {_size_text(info['free'])}，{photos}{fs} "
            f"({info['path']})")


def candidate_cards(finder=None, system: Optional[str] = None, mounts_text: Optional[str] = None) -> list[dict]:
    """The volumes to offer: every folder the finder returns (it has a DCIM folder), described, minus those on an
    ordinary disk's file system. Never offers the system disk."""
    out = []
    for c in (finder or find_cards_mounting)():
        info = describe_card(c, system, mounts_text)
        if info["fs"] in DISK_FILESYSTEMS:
            continue
        out.append(info)
    return out


def find_cards_mounting() -> list[Path]:
    """find_cards(), and on Linux, when none is mounted, mount the removable volumes and look again."""
    cards = find_cards()
    if not cards and mount_removables():
        cards = find_cards()
    return cards


def check_ready(card: Path, need: int) -> list[str]:
    """Plain-language problems that stop the card step, each with its fix. Empty list = ready."""
    card = Path(card)
    if not card.is_dir():
        return [f"找不到卡的文件夹 {card}。请把卡插到读卡器里再试一次。"]
    if not has_dcim(card):
        return ["这张卡还没有在相机里准备过。修复：把它放进相机，在相机里格式化"
                "（MENU > Setup > Format），拍一张照片，然后再插回电脑。"]
    probs = []
    probe = card / ".gx80-write-test"
    try:
        with open(probe, "wb") as f:
            f.write(b"x")
        probe.unlink()
    except OSError:
        probs.append("这张卡无法写入（被写保护或只读）。修复：取出卡，把侧面的小开关从 LOCK 位置拨开，"
                     "再插回去。")
    free = shutil.disk_usage(card).free
    if free < need + MIN_FREE_MARGIN:
        probs.append(f"这张卡的可用空间不够：剩余 {free // 1048576} MB，"
                     f"需要 {(need + MIN_FREE_MARGIN) // 1048576} MB。修复：使用至少 1 GB 的卡，"
                     "并在相机里格式化（格式化会清空卡：请先备份照片）。")
    return probs


def root_files(card: Path) -> list[Path]:
    out = []
    for e in sorted(os.scandir(card), key=lambda e: e.name.upper()):
        if e.is_file() and not e.name.startswith("."):
            out.append(Path(e.path))
    return out


def stamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


LAST_SETTLE = ""        # what the last prepare() did to the card at the end: "ejected" or "synced"


def verify_card_files(card, expected) -> list[str]:
    """Problems (plain language) with the files expected on the card [(name, sha256)]; leftovers of an interrupted
    write ('*.novatmp') count as problems. Empty list = as written."""
    nc = _nova_card()
    probs = []
    for name, digest in expected:
        p = nc.card_path_of(Path(card), name)
        if p is None:
            probs.append(f"{name} is not on the card")
        elif sha_file(p) != digest:
            probs.append(f"{name} on the card is not what was written")
    try:
        for e in os.scandir(card):
            if e.name.upper().endswith(".NOVATMP"):
                probs.append(f"{e.name} is a leftover of a write that did not finish")
    except OSError as e:
        probs.append(f"the card cannot be read: {e}")
    return probs


def settle_card(card, expected, ui, run=None, which=None, system=None) -> str:
    """Get everything onto the card for real, then eject it. Returns "ejected" or "synced".

    A card taken out of the computer without being ejected can lose what was written last (the rename of the last
    file did exactly that on 2026-11-23: the camera's loader then found no GX80LDR.BIN). So after writing:
      * everything is flushed to the device (sync);
      * Linux: the card is unmounted, mounted again and the files are CHECKED again from what really is on it, then
        it is unmounted and the reader powered off. This is the only check that proves the data is on the card;
      * macOS / Windows: flushed and ejected as far as the system allows (not yet tested there)."""
    import platform
    import re
    import shutil
    import subprocess
    system = system or platform.system()
    run = run or subprocess.run
    which = which or shutil.which
    if hasattr(os, "sync"):
        os.sync()

    def out(cmd, timeout=60):
        try:
            r = run(cmd, capture_output=True, text=True, timeout=timeout)
            return r.returncode, (r.stdout or "").strip()
        except (OSError, subprocess.SubprocessError):
            return 1, ""

    if system == "Linux" and which("udisksctl") and which("findmnt") and which("lsblk"):
        # Only a volume that IS the card: the folder must be the mount point itself and the file system FAT or exFAT.
        # (findmnt --target also answers for a folder somewhere on a system disk; that must never be unmounted.)
        import shlex
        rc, info = out(["findmnt", "-n", "-P", "-o", "SOURCE,TARGET,FSTYPE", "--target", str(card)])
        fields = dict(kv.split("=", 1) for kv in shlex.split(info) if "=" in kv) if rc == 0 and info else {}
        src = fields.get("SOURCE", "")
        is_card = (src.startswith("/dev/") and fields.get("FSTYPE") in ("vfat", "exfat")
                   and os.path.realpath(fields.get("TARGET", "")) == os.path.realpath(str(card)))
        if is_card:
            rc, parent = out(["lsblk", "-no", "PKNAME", src])
            parent = f"/dev/{parent.splitlines()[0]}" if rc == 0 and parent else None
            if out(["udisksctl", "unmount", "-b", src, "--no-user-interaction"])[0] == 0:
                rc, text = out(["udisksctl", "mount", "-b", src, "--no-user-interaction"])
                m = re.search(r" at (.+?)\.?$", text) if rc == 0 else None
                if m:
                    again = Path(m.group(1))
                    probs = verify_card_files(again, expected)
                    if probs:
                        raise InstallerError("把卡刷写并重新挂载之后，卡上的内容与写入的不一致："
                                             + "; ".join(probs) + "。请不要用这张卡做更新；"
                                             "重新运行这一步（或者换一张卡）。", EXIT_WRITE)
                    ui.say("  卸载并重新挂载卡之后再次检查：所有文件都在卡上")
                    out(["udisksctl", "unmount", "-b", src, "--no-user-interaction"])
                else:
                    ui.say("  （无法重新挂载卡来做检查；卸载时已经刷写过一次）")
                if parent:
                    out(["udisksctl", "power-off", "-b", parent, "--no-user-interaction"])
                return "ejected"
        return "synced"
    if system == "Darwin":
        return "ejected" if out(["diskutil", "eject", str(card)])[0] == 0 else "synced"
    if system == "Windows":
        import time
        drive = (str(card)[:2] if len(str(card)) >= 2 and str(card)[1] == ":" else "")
        if drive:
            out(["powershell", "-NoProfile", "-Command",
                 f"(New-Object -comObject Shell.Application).Namespace(17).ParseName('{drive}').InvokeVerb('Eject')"],
                timeout=30)
            for _ in range(10):
                if not os.path.isdir(drive + "\\"):
                    return "ejected"
                time.sleep(0.5)
    return "synced"


def prepare(t: Targets, prof: dict, card: Path, purpose: str, ui, dry_run: bool = False, force: bool = False,
            nova_zip: Optional[Path] = None, confirm: bool = True, model: Optional[str] = None) -> int:
    global LAST_SETTLE
    LAST_SETTLE = ""
    nc = _nova_card()
    card = Path(card)
    writes, _ = plan_files(t, prof, purpose, model)
    # the release is opened before the card is touched (its names are the only thing checked; see nova_release_files)
    nova_files = nova_release_files(nova_zip) if (purpose == "final" and nova_zip) else {}
    if nova_files:
        nova_release_matches(prof, nova_zip)
    need0 = (sum((src.stat().st_size if isinstance(src, Path) else len(src)) for _, _, src, _, _ in writes)
             + sum(len(d) for d in nova_files.values()))
    probs = check_ready(card, need0) if not dry_run else ([] if has_dcim(card) or force else
                                                           check_ready(card, need0)[:1])
    if force and probs and probs[0].startswith("这张卡还没有在相机里准备过"):
        probs = probs[1:]
    if probs:
        raise InstallerError("\n".join(probs), EXIT_START)
    for _, what, src, _, pkg in writes:
        if pkg:
            ui.say(f"正在校验 {what}：{src.name} ……")
            verify_package(t, prof, pkg)

    # what to move out of the card root into GX80HOLD/<stamp>/
    tp_sha = prof["test_payload"]["sha256"]
    holds = []
    for f in root_files(card):
        up = f.name.upper()
        if purpose == "final":
            if up == card_file_name(prof, model).upper():
                holds.append(f)
            elif up == LOADER_FILE and sha_file(f) == tp_sha:
                holds.append(f)
        elif purpose == "loader-test":
            if up.endswith(".NOVATMP"):        # a file whose rename never reached the card
                holds.append(f)
        else:
            holds.append(f)     # the owner flashed with nothing else in the card root

    need = (sum((src.stat().st_size if isinstance(src, Path) else len(src)) for _, _, src, _, _ in writes)
            + sum(len(d) for d in nova_files.values()))
    free = shutil.disk_usage(card).free
    ui.title(f"SD 卡：{card}  （{purpose}）")
    for f in holds:
        ui.say(f"  移动   {f.name}  ->  {HOLD_DIR}/<日期时间>/{f.name}")
    for name, what, src, digest, _ in writes:
        ui.say(f"  写入   {name}  （{what}，SHA-256 {digest[:16]}……）")
    for name, data in sorted(nova_files.items()):
        ui.say(f"  写入   {name}  （NOVA 发行版 {nova_zip.name}，{max(1, len(data) // 1024):>7} KiB）")
    if not holds and not writes and not nova_files:
        ui.say("  没有需要做的事")
    if free < need + MIN_FREE_MARGIN:
        raise InstallerError(f"这张卡的可用空间不够（剩余 {free // 1048576} MB，"
                             f"需要 {(need + MIN_FREE_MARGIN) // 1048576} MB）。", EXIT_START)
    if dry_run:
        ui.say("[演练] 没有改动存储卡。")
        return 0
    if confirm:
        ui.require_yes("按上面列出的内容改动存储卡？")

    written_nova: list[str] = []
    try:
        if holds:
            hold = nc.unique_dir(card / HOLD_DIR, stamp())
            hold.mkdir(parents=True)
            for f in holds:
                before = sha_file(f)
                dst = hold / f.name
                shutil.move(str(f), str(dst))
                if sha_file(dst) != before:
                    raise InstallerError(f"把 {f.name} 移动到 {hold} 时内容发生了变化", EXIT_WRITE)
            ui.say(f"已把 {len(holds)} 个文件移动到 {hold}")
        for name, what, src, digest, _ in writes:
            data = src.read_bytes() if isinstance(src, Path) else src
            dst = nc.target_path(card, name)
            ui.say(f"正在把 {what} 复制到 {dst} ……")
            nc.write_file(dst, data)
            got = sha_file(dst)
            if got != digest:
                raise InstallerError(f"复制之后卡上的 {name} 与源文件不一致（实际 {got[:16]}……）。"
                                     "这张卡可能有问题：请换一张卡。", EXIT_WRITE)
            ui.say(f"  已回读并校验 {name}")
        for name, data in sorted(nova_files.items()):
            dst = nc.target_path(card, name)
            if name.startswith(LUTS_DIR + "/") and dst.exists():
                ui.say(f"  保留   {name}（卡上已经有你自己的 LUT）")
                continue
            ui.say(f"正在把 NOVA 发行版的 {name} 复制到 {dst} ……")
            nc.write_file(dst, data)
            if sha_file(dst) != hashlib.sha256(data).hexdigest():
                raise InstallerError(f"写完之后卡上的 {name} 和要写的内容不一样。"
                                     "这张卡可能有问题：请换一张卡。", EXIT_WRITE)
            written_nova.append(name)
    except OSError as e:
        raise InstallerError(f"写入存储卡失败：{e}。请先解决问题（卡满了吗？写保护开关？），"
                             "然后重新运行这一步。", EXIT_WRITE) from None

    ui.say("正在确认所有内容都已经写进卡里……")
    expected = [(name, digest) for name, _, _, digest, _ in writes]
    expected += [(name, hashlib.sha256(nova_files[name]).hexdigest()) for name in written_nova]
    LAST_SETTLE = settle_card(card, expected, ui)
    ui.say("存储卡已就绪。" + ("已刷写、重新检查并弹出：请把它从电脑上取下来。"
                               if LAST_SETTLE == "ejected" else
                               "取出之前请先在电脑上安全弹出。"))
    return 0


def nova_release_matches(prof: dict, nova_zip: Path) -> None:
    """A NOVA build only works on the firmware version it was built for. Releases made by the current
    make_release.py carry no firmware field and are v1.2 builds; a release for 1.3 must say "firmware": "1.3"."""
    import json
    import zipfile
    try:
        with zipfile.ZipFile(nova_zip) as z:
            m = json.loads(z.read("NOVA-MANIFEST.json").decode("utf-8"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        raise InstallerError(f"{nova_zip} 不是 NOVA 发行包（{e}）。", EXIT_START) from None
    fw = m.get("firmware", "1.2")
    fws = [str(x) for x in fw] if isinstance(fw, list) else [str(fw)]     # a list: card-dispatcher release (1.2 + 1.3)
    fw = " / ".join(fws)
    if prof["label"] not in fws:
        raise InstallerError(f"这个 NOVA 发行版（{m.get('version', '?')}）是为相机固件 {fw} 构建的，"
                             f"但这台相机的固件是 {prof['label']}。修复：下载适用于固件 "
                             f"{prof['label']} 的 NOVA 发行版。卡上没有放入 NOVA。", EXIT_START)


def nova_release_files(nova_zip: Path) -> dict[str, bytes]:
    """The files of a NOVA release archive, keyed by the name each one gets on the card (`LUTS/X.CUB` keeps its folder,
    a release packed inside one top folder such as `NOVA-1.0.0c/` is flattened).

    ONLY NAMES ARE LOOKED AT: the manifest is neither read nor compared. The camera reads the files and never the
    manifest, so a release packed without regenerating `NOVA-MANIFEST.json` is perfectly usable, and the installer is
    not supposed to refuse it - it must stay able to write builds made later, with names it has never seen."""
    import zipfile
    try:
        with zipfile.ZipFile(nova_zip) as z:
            entries = [(i.filename, z.read(i)) for i in z.infolist() if not i.is_dir()]
    except (OSError, zipfile.BadZipFile) as e:
        raise InstallerError(f"{nova_zip} 打不开（{e}）：这不是一个压缩包。", EXIT_START) from None

    out: dict[str, bytes] = {}
    for path, data in entries:
        parts = [p for p in path.replace("\\", "/").split("/") if p]
        if not parts:
            continue
        name = parts[-1]
        if len(parts) > 1 and parts[0].upper() == LUTS_DIR:
            name = LUTS_DIR + "/" + name
        if name.upper() == NOVA_MANIFEST:
            continue        # the old list is not taken along: nothing here checks it, the camera does not read it
        out[name.upper()] = data
    if NOVA_LOADER not in out:
        raise InstallerError(f"这个包里没有 {NOVA_LOADER}（NOVA 的启动文件），卡上不会有 NOVA。"
                             f"包里只有：{', '.join(sorted(out)) or '（空）'}。", EXIT_START)
    if len(out[NOVA_LOADER]) <= 2048 and not any(p in out for p in NOVA_PAYLOADS):
        raise InstallerError(f"包里有 {NOVA_LOADER}，但它只有 {len(out[NOVA_LOADER])} 字节，是分派器；"
                             f"包里没有 {' / '.join(NOVA_PAYLOADS)}，卡上一个 NOVA 都没有。", EXIT_START)
    return out


def check_card(t: Targets, prof: dict, card: Path, purpose: str, ui, model: Optional[str] = None) -> int:
    """Re-verify the card (e.g. after ejecting and re-inserting it, so the data comes from the card, not a cache)."""
    nc = _nova_card()
    writes, _ = plan_files(t, prof, purpose, model)
    bad = []
    for name, what, _, digest, _ in writes:
        p = nc.card_path_of(Path(card), name)
        if p is None:
            bad.append(f"{name} 不存在")
        elif sha_file(p) != digest:
            bad.append(f"{name} 内容不一致")
        else:
            ui.say(f"  正常  {name}（{what}）")
    others = [f.name for f in root_files(Path(card)) if f.name.upper() not in {w[0].upper() for w in writes}]
    if others and purpose != "final":
        ui.warn("卡的根目录里还有其他文件：" + ", ".join(others) + "（项目所有者刷写时是空的）")
    if bad:
        raise InstallerError("存储卡检查失败：" + "; ".join(bad), EXIT_VERIFY)
    return 0
