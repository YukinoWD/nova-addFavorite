"""Command line of the installer engine (the native app starts `engine`; `wizard` is the same text program).

  python -m gx80inst wizard                         guided installation in the terminal (text version)
  python -m gx80inst env                            check this computer (Python, libusb, permissions, files)
  python -m gx80inst check   [--simulate S]         read-only: identify the camera, decide if it is supported
  python -m gx80inst package [--rebuild [--official GX80_V12.bin]] [--route R]
  python -m gx80inst prepare-card CARD --for flash:key|flash:loader6|final|restore [--nova ZIP] [--dry-run]
  python -m gx80inst check-card   CARD --for ...     re-read the card and compare hashes
  python -m gx80inst install [--dry-run] [--route tested|direct|with-rehearsal] [--card CARD] [--nova ZIP]
  python -m gx80inst verify  [--simulate S]         read-only: confirm the project firmware is installed

Without --nova the final card step asks which NOVA release (.zip) to copy to the card; that question may be
skipped (the firmware works without it, you just put the release on the card yourself later).

Exit codes: 0 ok | 1 verification failed | 2 cannot start | 3 camera not supported | 4 write failed part-way |
5 stopped by the user. Every run writes a log file (path printed at the end).
"""
from __future__ import annotations

import argparse
import os
import platform
import sys
from pathlib import Path

from . import (EXIT_ABORTED, EXIT_OK, EXIT_REFUSED, EXIT_START, EXIT_VERIFY, EXIT_WRITE, InstallerError,
               __product__, __version__, paths, usbshim)
from . import card as cardmod
from .camera import FakeCamera, RealCamera, ScriptRunner
from .flow import Flow
from .state import Lock
from .package import (build_package, check_project_key, package_path, rebuild_prerequisites, rebuild_selftest,
                      verify_package)
from .targets import Targets
from .ui import UI, default_log_path


def make_camera(t, ui, simulate):
    return FakeCamera(t, simulate) if simulate else RealCamera(t, ui)


def cmd_env(t, ui, a) -> int:
    ui.title("这台电脑")
    ok = True
    ui.say(f"  Python {sys.version.split()[0]} on {platform.system()} {platform.release()} ({platform.machine()})")
    if sys.version_info < (3, 8):
        ui.say("  PROBLEM: Python 3.8 or newer is needed.")
        ok = False
    lib = usbshim.libusb_available()
    ui.say(f"  libusb-1.0: {lib or 'NOT FOUND'}")
    if not lib:
        ok = False
        ui.say("  PROBLEM: libusb-1.0 is needed to talk to the camera. Download the installer again (it carries its "
               "own copy).")
    if platform.system() == "Linux":
        rules = [p for p in sorted(Path("/etc/udev/rules.d").glob("*.rules"))
                 if "2370" in p.read_text(errors="ignore") and "04da" in p.read_text(errors="ignore").lower()] \
            if Path("/etc/udev/rules.d").is_dir() else []
        ui.say(f"  udev rule for 04da:2370: {rules[0] if rules else 'not installed (needed unless you run as root)'}")
    root = paths.repo_root()
    for s in paths.SCRIPTS:
        p = paths.script(s)
        ui.say(f"  {p.name}: {'found' if p.is_file() else 'MISSING'}")
        ok &= p.is_file()
    try:
        check_project_key(t)
        ui.say(f"  project key: OK")
    except InstallerError as e:
        ui.say(f"  project key: {e}")
        ok = False
    for extra in ("decrypted_v12/program.plaintext.bin", "dumps"):
        ui.say(f"  {extra}: {'found' if (root / extra).exists() else 'MISSING (needed by gx80_pubkey_patch.py)'}")
    miss = rebuild_prerequisites()
    ui.say("  rebuild self-test (maintainer only): " + ("available" if not miss else "not available here"))
    ui.say("结论：" + ("就绪" if ok else "未就绪（见上面的问题）"))
    return EXIT_OK if ok else EXIT_START


def cmd_check(t, ui, a) -> int:
    flow = Flow(t, ui, make_camera(t, ui, a.simulate), ScriptRunner(ui, True))
    ui.say("只读检查。不会向相机写入任何内容。")
    d = flow.check()
    ui.result = ("正常：这台相机可以使用（" + d.summary() + "）。" if d.supported
                 else "不可用：见上面的“问题”。没有做任何更改。")
    return d.exit_code


def cmd_verify(t, ui, a) -> int:
    flow = Flow(t, ui, make_camera(t, ui, a.simulate), ScriptRunner(ui, True))
    code = flow.verify()
    ui.result = flow.result_line
    return code


def cmd_package(t, ui, a) -> int:
    profs = [t.profile_by_id(a.firmware)] if a.firmware else t.data["firmware"]
    ok = True
    for prof in profs:
        names = list(prof["packages"]) if a.all or a.build else \
            list(prof["routes"][a.route or prof["default_route"]]["packages"])
        ui.title(f"Firmware {prof['label']}: project package(s)")
        if a.build:
            for n in names:
                out = package_path(prof, n)
                if out.is_file() and not a.force:
                    ui.say(f"  {n}: {out} exists (use --force to rebuild it)")
                    continue
                got = build_package(t, prof, n, out, ScriptRunner(ui, a.dry_run), ui, a.official, a.keep)
                if got:
                    ui.say(f"  {n}: built {out}  SHA-256 {got}")
            if a.dry_run:
                continue
        for n in names:
            if a.rebuild and not package_path(prof, n).is_file():
                ui.say(f"  {n}: not built yet (the rebuild below builds it)")
                continue
            try:
                info = verify_package(t, prof, n)
            except InstallerError as e:
                ui.say(f"  {n}: {e}")
                ok = False
                continue
            ui.say(f"  {n}: {info['path']}")
            ui.say(f"      SHA-256 {info['sha256']}  size {info['size']}  header {info['header_version']}  "
                   f"signature {info['signature']}")
        if a.rebuild:
            ui.title(f"Firmware {prof['label']}: rebuild self-test (offline)")
            r = rebuild_selftest(t, prof, names, ScriptRunner(ui, a.dry_run), ui, a.official, a.keep)
            if not a.dry_run:
                ui.say("Self-test: " + ("PASSED, every rebuild is bit-identical" if r else "FAILED"))
                ok &= r
    return EXIT_OK if ok else 1


def nova_zip_arg(a):
    """--nova ZIP, or GX80_NOVA_ZIP. None = not given: the final card step asks for it, and may be skipped."""
    if getattr(a, "nova", None):
        return Path(a.nova)
    return paths.external_nova()


def cmd_prepare(t, ui, a) -> int:
    prof = t.profile_by_id(getattr(a, "firmware", None) or "v1.2")
    nz = nova_zip_arg(a) if a.purpose == "final" else None
    if a.purpose == "final" and nz is None:
        ui.say("没有指定 --nova：卡上不会放 NOVA 发行版（需要时用 --nova ZIP 指定）。")
    return cardmod.prepare(t, prof, Path(a.card), a.purpose, ui, dry_run=a.dry_run, force=a.force, nova_zip=nz,
                           model=getattr(a, "model", None))


def cmd_check_card(t, ui, a) -> int:
    prof = t.profile_by_id(getattr(a, "firmware", None) or "v1.2")
    return cardmod.check_card(t, prof, Path(a.card), a.purpose, ui, model=getattr(a, "model", None))


def cmd_install(t, ui, a) -> int:
    sim = a.simulate or ("stock" if a.dry_run and not a.real_camera else None)
    if a.simulate and not a.dry_run:
        raise InstallerError("--simulate 只能和 --dry-run 一起使用")
    cam = make_camera(t, ui, sim)
    if a.dry_run:
        ui.box(["演练：不会向相机、存储卡或任何其他地方写入任何内容。",
                "相机是" + (f"模拟的（'{sim}'）。" if sim else "真实设备，但只做读取。")])
    nz = nova_zip_arg(a)
    flow = Flow(t, ui, cam, ScriptRunner(ui, a.dry_run), dry_run=a.dry_run, route=a.route, card=a.card,
                nova_zip=str(nz) if nz else None, skip_backup=a.skip_backup)
    try:
        if a.dry_run:
            code = flow.install()
        else:
            with Lock():
                code = flow.install()
    finally:
        ui.result = flow.result_line
    return code


UDEV_RULE_DST = "/etc/udev/rules.d/60-gx80-service.rules"


def _udev_rule_missing() -> bool:
    if platform.system() != "Linux" or os.geteuid() == 0:
        return False
    rules = Path("/etc/udev/rules.d")
    return not (rules.is_dir() and any("2370" in p.read_text(errors="ignore") for p in rules.glob("*.rules")))


def offer_udev_rule(ui) -> None:
    """Linux only: the camera's USB service interface needs a udev rule. In the app this is one button (the system
    asks for the password); the text installer keeps telling the user what to run."""
    if not _udev_rule_missing() or not hasattr(ui, "screen"):
        return
    src = paths.INSTALLER_DIR / "udev" / "60-gx80-service.rules"
    r = ui.screen(key="usb-permission", icon="usb", headline="允许访问相机",
                  text="在 Linux 上，程序要通过 USB 与相机通信，需要你先授权。这里只会安装一条很小的规则，"
                       "只需一次。密码由系统询问，安装程序不会看到它。",
                  button="允许", secondary="现在不要")
    if r != "primary":
        return
    if not src.is_file():
        ui.say(f"问题：安装程序里缺少规则文件 {src}。")
        return
    import shutil
    import subprocess
    cmd = f"cp '{src}' '{UDEV_RULE_DST}' && udevadm control --reload-rules && udevadm trigger"
    if not shutil.which("pkexec"):
        ui.say("问题：这个系统没有 pkexec。请在终端里执行下面的命令，然后重新启动安装程序：\n"
               f"  sudo sh -c \"{cmd}\"")
        return
    rc = subprocess.run(["pkexec", "sh", "-c", cmd]).returncode
    ui.say("已允许 USB 访问。" if rc == 0 else
           f"问题：USB 规则没能安装（退出码 {rc}）。如果你取消了密码询问，请重新启动安装程序。")


def cmd_wizard(t, ui, a) -> int:
    """The text version of the guided installation: computer check, then install or remove NOVA."""
    ui.box([f"{__product__} 安装程序 " + __version__,
            "为 LUMIX GX80 / GX85 / GX7 Mark II 做好准备，以便运行 NOVA。你需要：相机（电池已充满电）、",
            "相机的 USB 线、相机的 SD 卡，以及这台电脑上的一个读卡器。"])
    offer_udev_rule(ui)
    if selftest(t, ui, quiet=True) != EXIT_OK:
        ui.result = "未完成：这台电脑还没准备好（见上面的“问题”）。没有做任何更改。"
        return EXIT_START
    nz = nova_zip_arg(a)
    if getattr(a, "demo", False):
        ui.box(["演示：模拟的相机和存储卡。不会从任何设备读取，也不会写入任何设备。"])
        flow = Flow(t, ui, FakeCamera(t, getattr(a, "simulate", None) or "stock"), ScriptRunner(ui, True),
                    route=a.route, nova_zip=str(nz) if nz else None, demo=True, mode=getattr(a, "mode", None))
    else:
        flow = Flow(t, ui, RealCamera(t, ui), ScriptRunner(ui, False), route=a.route,
                    nova_zip=str(nz) if nz else None, mode=getattr(a, "mode", None))
    try:
        with Lock():
            code = flow.run_wizard()
    finally:
        ui.result = flow.result_line
        ui.next_steps = flow.next_steps
    return code


def selftest(t, ui, quiet: bool = False) -> int:
    """Checks that need no camera: Python, libusb, USB permission, project files, firmware packages, key, the
    decision logic on simulated cameras, and that logs and progress can be saved."""
    from .state import state_dir
    ui.title("检查这台电脑（不需要相机）")
    probs, notes = [], []
    if sys.version_info < (3, 8):
        probs.append("需要 Python 3.8 或更新的版本。修复：从 python.org 安装 Python。")
    lib = usbshim.libusb_available()
    if not lib:
        probs.append("缺少 USB 库（libusb）。修复：重新下载安装程序（它自带一份）；"
                     "在 Linux 上从源码运行时，请安装软件包 'libusb-1.0'。")
    sysname = platform.system()
    if sysname == "Linux" and os.geteuid() != 0:
        rules = Path("/etc/udev/rules.d")
        ok = rules.is_dir() and any("2370" in p.read_text(errors="ignore") for p in rules.glob("*.rules"))
        if not ok:
            probs.append("缺少相机所需的 USB 权限。修复：运行 install-linux.sh，"
                         "在它询问是否添加 USB 规则时回答 'y'。")
    if sysname == "Windows":
        notes.append("Windows：相机的 USB 驱动（通过 Zadig 安装 WinUSB）只能在相机连接时检查；见指南。")
    for s in paths.SCRIPTS:
        if not paths.script(s).is_file() and s not in ("rebuild",):
            probs.append(f"缺少项目文件 {paths.SCRIPTS[s]}。修复：下载完整的项目文件夹。")
    try:
        check_project_key(t)
    except InstallerError as e:
        probs.append(str(e))
    for prof in t.data["firmware"]:
        for n in prof["routes"][prof["default_route"]]["packages"]:
            if not package_path(prof, n).is_file():
                notes.append(f"固件 {prof['label']} 的固件包 '{n}'：需要时会从 Panasonic 官方文件构建")
                continue
            try:
                verify_package(t, prof, n)
                notes.append(f"固件 {prof['label']} 的固件包 '{n}'：正常")
            except InstallerError as e:
                probs.append(f"固件 {prof['label']} 的固件包 '{n}'：{e}")
    for scen, want in (("stock", 0), ("stock,fw=v1.3", 0), ("installed", 0), ("version=0x0110", 3),
                       ("stock,area=0x001,model=DMC-GX85,retail", 0), ("modified", 1)):
        from .targets import decide
        d = decide(t, FakeCamera(t, scen).facts())
        if d.exit_code != want:
            probs.append(f"对模拟相机 '{scen}' 的内部判定检查失败")
    for d in (paths.log_dir(), state_dir(), paths.backup_dir()):
        try:
            d.mkdir(parents=True, exist_ok=True)
            p = d / ".write-test"
            p.write_text("x")
            p.unlink()
        except OSError:
            probs.append(f"无法写入 {d}。修复：把安装程序文件夹移到你有写入权限的位置"
                         "（例如“文档”文件夹）。")
    if not quiet:
        for n in notes:
            ui.say("  正常：" + n)
    for p in probs:
        ui.say("  问题：" + p)
    ui.say("电脑检查：" + ("通过" if not probs else "未通过"))
    return EXIT_OK if not probs else EXIT_START


def cmd_selftest(t, ui, a) -> int:
    code = selftest(t, ui)
    ui.result = ("已就绪：这台电脑可以开始了。下一步：打开安装程序并按步骤操作。"
                 if code == EXIT_OK else "未就绪：请先解决上面的“问题”，然后重新运行检查。")
    return code


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gx80inst", description="GX80 first-time installer")
    ap.add_argument("--version", action="version", version=f"gx80inst {__version__}")
    ap.add_argument("--log-dir", help="where to write the log file")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("engine", help="the installation for the native app (JSON lines on stdin/stdout)")
    s.add_argument("--route", help=argparse.SUPPRESS)
    s.add_argument("--nova", help="NOVA release .zip for the card (asked for when omitted)")
    s.add_argument("--demo", action="store_true", help="simulated camera and card (for trying the app; writes nothing)")
    s.add_argument("--simulate", metavar="SCENARIO", help="with --demo: start state of the simulated camera")
    s.add_argument("--mode", choices=("install", "uninstall"), help="skip the first question and do this")
    s.set_defaults(fn=cmd_engine_placeholder)
    s = sub.add_parser("wizard", help="guided installation, text version")
    s.add_argument("--route", help=argparse.SUPPRESS)
    s.set_defaults(fn=cmd_wizard)
    s = sub.add_parser("env", help="check this computer (details)")
    s.set_defaults(fn=cmd_env)
    s = sub.add_parser("selftest", help="check this computer before connecting the camera")
    s.set_defaults(fn=cmd_selftest)
    for name, fn in (("check", cmd_check), ("verify", cmd_verify)):
        s = sub.add_parser(name)
        s.add_argument("--simulate", metavar="SCENARIO", help="use a simulated camera (testing)")
        s.set_defaults(fn=fn)
    s = sub.add_parser("package", help="verify the firmware package; --rebuild = offline self-test")
    s.add_argument("--rebuild", action="store_true")
    s.add_argument("--build", action="store_true", help="build missing package files from the official file")
    s.add_argument("--force", action="store_true", help="with --build: rebuild even if the file exists")
    s.add_argument("--firmware", help="v1.2 or v1.3 (default: all)")
    s.add_argument("--official", help="path to the official GX80_V1x.bin or .zip (for --build / --rebuild)")
    s.add_argument("--route")
    s.add_argument("--all", action="store_true", help="all packages, not just the route's")
    s.add_argument("--keep", action="store_true", help="keep rebuilt files in the work folder")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_package)
    for name, fn in (("prepare-card", cmd_prepare), ("check-card", cmd_check_card)):
        s = sub.add_parser(name)
        s.add_argument("card")
        s.add_argument("--for", dest="purpose", required=True,
                       help="flash:key | flash:loader6 | flash:identical | final | restore")
        s.add_argument("--model", help="camera body the file name follows (DMC-GX80, DMC-GX85, DMC-GX7MK2); "
                                       "default DMC-GX80")
        s.add_argument("--firmware", choices=("v1.2", "v1.3"),
                       help="which firmware profile the card is prepared for (default v1.2)")
        if name == "prepare-card":
            s.add_argument("--nova", help="NOVA release .zip to put on the card (with --for final)")
            s.add_argument("--dry-run", action="store_true")
            s.add_argument("--force", action="store_true", help="write even if the folder has no DCIM folder")
        s.set_defaults(fn=fn)
    s = sub.add_parser("install", help="the one-time camera-side steps")
    s.add_argument("--dry-run", action="store_true", help="change nothing; simulated camera unless --real-camera")
    s.add_argument("--real-camera", action="store_true", help="with --dry-run: read the real camera (read-only)")
    s.add_argument("--simulate", metavar="SCENARIO", help="with --dry-run: start state of the simulated camera")
    s.add_argument("--route")
    s.add_argument("--card", help="card folder (otherwise asked when needed)")
    s.add_argument("--nova", help="NOVA release .zip for the card (asked for when omitted)")
    s.add_argument("--skip-backup", action="store_true", help=argparse.SUPPRESS)
    s.set_defaults(fn=cmd_install)
    return ap


HELP_SCREEN = {
    EXIT_START: ["安装程序无法继续。没有做任何不可逆的操作。",
                 "- 请阅读上面的“问题 / 错误”那一行：它说明了要修什么。",
                 "- 找不到相机：检查线缆，关闭相机再打开，试试安装程序",
                 "  描述的服务模式启动方式。",
                 "- 然后重新启动安装程序。它会从相机实际所处的状态继续。"],
    EXIT_REFUSED: ["不支持这台相机或它当前的状态（见“问题”那一行）。",
                   "没有做任何更改。如果提示电池没有充满：请充满后再试一次。"],
    EXIT_VERIFY: ["有一项检查没有给出预期结果。为了安全，安装程序停下了。",
                  "- 请不要自己去更新相机。",
                  "- 如果相机仍能正常使用：关闭它，取出电池等 10 秒，",
                  "  然后重新启动安装程序。",
                  "- 如果相机无法开机：把日志文件（路径见下方）发给项目。"],
    EXIT_WRITE: ["某个写入步骤中途停止了。",
                 "- 相机 RAM 步骤：在相机上选择“否”，取出电池；不会有任何损失。",
                 "- 存储卡步骤：确认卡没有写保护、也没有满，然后重新开始。",
                 "- 如果再次出现，请把日志文件发出来。"],
    EXIT_ABORTED: ["你停止了安装程序。如果相机上正在做固件更新，请让它自行完成。",
                   "准备好之后随时可以重新启动安装程序。"],
}


def cmd_engine_placeholder(t, ui, a):          # replaced in main(); the parser needs a callable
    raise InstallerError("internal: engine runs outside the text UI")


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if a.cmd == "engine":                      # protocol on stdout only: no text-UI output at all
        from .engine import run_engine
        try:
            t = Targets.load(paths.targets_file())
        except InstallerError as e:
            sys.stderr.write(f"ERROR: {e}\n")
            return e.code
        return run_engine(t, a, cmd_wizard, HELP_SCREEN)
    log_dir = Path(a.log_dir) if a.log_dir else paths.log_dir()
    ui = UI(default_log_path(log_dir, a.cmd))
    ui.result = ""
    code = EXIT_OK
    try:
        t = Targets.load(paths.targets_file())
        code = a.fn(t, ui, a)
    except InstallerError as e:
        ui.say("")
        ui.say(f"错误：{e}")
        code = e.code
    except KeyboardInterrupt:
        ui.say("\n已停止（Ctrl+C）。")
        code = EXIT_ABORTED
    except Exception as e:  # unexpected: keep the traceback in the log
        import traceback
        ui.log(traceback.format_exc())
        ui.say(f"\n意外错误：{e!r}。请把日志文件发出来。")
        code = EXIT_START
    if code != EXIT_OK and a.cmd in ("wizard", "install"):
        ui.box(["现在该怎么做"] + HELP_SCREEN.get(code, HELP_SCREEN[EXIT_START]))
    if not ui.result:
        ui.result = "完成。" if code == EXIT_OK else "未完成：请查看上面的信息。"
    ui.say("")
    ui.raw(ui.result)
    ui.raw(f"（退出码 {code}；日志文件：{ui.log_path}）")
    ui.close()
    return code
