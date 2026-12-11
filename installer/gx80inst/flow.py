"""The guided installation. Everything is detected automatically; the user only does physical things (cable,
battery, card, buttons) and confirms each irreversible step once. Read-only checks before and after every step.
--dry-run walks the same steps against a simulated camera and changes nothing anywhere."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Callable, Optional

from . import (EXIT_ABORTED, EXIT_OK, EXIT_REFUSED, EXIT_START, EXIT_VERIFY, EXIT_WRITE, InstallerError, paths)
from . import card as cardmod
from .package import check_project_key, package_path, verify_package
from .state import Progress
from .targets import CameraFacts, Decision, Targets, decide, h, parse_identity

DISCLAIMER = [
    "这是非官方社区项目，没有任何担保，也不是 Panasonic 制作或支持的。",
    "相机的固件将被替换。如果相机在写固件的过程中断电，",
    "它可能再也无法开机，而且目前没有已知的修复方法。",
]

CONNECT = ("用相机的 USB 线把相机连到这台电脑（直接插在电脑上，不要经过 USB 集线器）。"
           "把模式拨盘转到 P。打开相机电源。")
SERVICE_START = ("没有找到相机。请先关闭相机，然后同时按住这三个按键："
                 "PLAYBACK、AF/AE LOCK 和右方向键，按住的同时打开相机电源。"
                 "屏幕亮起后松开。")

SERVICE_ACTIONS = ["关闭相机。",
                   "同时按住 PLAYBACK、AF/AE LOCK 和右方向键。",
                   "按住的同时打开相机电源，屏幕亮起后松开。"]

STATE_TEXT = {"stock": "Panasonic 官方固件，还没有安装任何东西",
              "keyed": "第一次更新已完成，第二次更新还没做",
              "installed": "已安装项目固件",
              "unknown": "已被改动，安装程序无法识别"}


def describe(ui, d: Decision, facts: Optional[CameraFacts]) -> None:
    ui.title("相机检查（不会做任何更改）")
    for n in d.notes:
        ui.say("  " + n)
    if d.state != "n/a":
        ui.say(f"  固件：{STATE_TEXT[d.state]}")
    if d.loader_ok is not None:
        ui.say("  SD 卡加载器测试：" + ("通过" if d.loader_ok else "未通过"))
    if d.unrestricted is not None:
        ui.say("  区域视频限制：" + ("无（与开发者的相机相同）" if d.unrestricted
                                     else "存在（可选解除：REGION-UNLOCK.md）"))
    for r in d.reasons:
        ui.say("  问题：" + r)
    ui.say("结论：" + ("可用" if d.supported else "这台相机不能使用"))


class Flow:
    def __init__(self, t: Targets, ui, cam, runner, dry_run: bool = False, route: Optional[str] = None,
                 card: Optional[str] = None, nova_zip: Optional[str] = None, skip_backup: bool = False,
                 card_finder: Optional[Callable] = None, ram_key_fn: Optional[Callable] = None, demo: bool = False,
                 mode: Optional[str] = None):
        self.t, self.ui, self.cam, self.runner = t, ui, cam, runner
        self.dry_run = dry_run
        self.demo = demo          # simulated camera and card, real screens and questions (never writes)
        self.mode = mode          # None = ask; "install" or "uninstall" to force
        self.route_name = route
        self.card = Path(card) if card else None
        self.nova_zip = Path(nova_zip) if nova_zip else None
        self.skip_backup = skip_backup
        self.card_finder = card_finder or cardmod.find_cards_mounting
        self.ram_key_fn = ram_key_fn
        self.last_facts: Optional[CameraFacts] = None
        self.progress = Progress() if not dry_run else None
        self.serial = "camera"
        self.step_no = 0
        self.steps_total = 0
        self.phase_names = ["连接", "备份", "更新 1", "更新 2", "完成"]   # shown by the native app
        self.next_steps: list = []
        self.card_ejected = False          # the last card step flushed, re-checked and ejected the card
        self.loader_repair = False         # the camera's SD loader test has not passed yet: repair the card, test again
        self.result_line = ""
        self.pending_key_problem = None
        self.model = ""                    # the camera's own model name (DMC-GX85), read on every camera check

    # ------------------------------------------------------------ prompt helpers (automatic in dry-run)
    def _pause(self, msg: str) -> str:
        if self.dry_run:
            self.ui.say(f"  [演练] 这里会等你操作：{msg}")
            return ""
        return self.ui.wait(msg) if hasattr(self.ui, "wait") else self.ui.ask_text(msg + " 完成后按回车。")

    def _confirm(self, word: str, what: str, if_fails: str) -> None:
        """The one confirmation of an irreversible step: what happens, what to do if it fails, type a word."""
        self.ui.say(f"如果失败：{if_fails}")
        if self.dry_run:
            self.ui.say(f"  [演练] 这里会要求你输入 {word} 来{what}")
            return
        self.ui.require_word(word, what)

    def _yes(self, prompt: str, default: bool = True) -> bool:
        if self.dry_run:
            self.ui.say(f"  [演练] 这里会询问：{prompt}（默认回答{'是' if default else '否'}）")
            return default
        return self.ui.ask_yes(prompt, default)

    # ------------------------------------------------------------ guided screens (native app only)
    def _modern(self) -> bool:
        """True with the native app (its UI has `screen`); the text installer and every dry-run keep the text prompts."""
        return (not self.dry_run) and hasattr(self.ui, "screen")

    def _screen(self, legacy, **kw):
        if not self._modern():
            return legacy()
        return self.ui.screen(**kw)

    def _working(self, headline: str, text: str = "") -> None:
        if self._modern() and hasattr(self.ui, "working"):
            self.ui.working(headline, text)

    def _phase(self, index: int) -> None:
        if self._modern() and hasattr(self.ui, "phases"):
            self.ui.phases(self.phase_names, index)

    def _last_phase(self) -> int:
        return len(self.phase_names) - 1

    def _step(self, title: str, phase: Optional[int] = None) -> None:
        self.step_no += 1
        n = f" / {self.steps_total}" if self.steps_total else ""
        self.ui.title(f"第 {self.step_no}{n} 步：{title}")
        if phase is not None:
            self._phase(phase)
        self._save(title)

    def _save(self, step: str, done: bool = False) -> None:
        if self.progress is not None:
            try:
                self.progress.save(self.serial, step, done=done)
            except OSError:
                pass

    # ------------------------------------------------------------ check
    def check(self, quiet: bool = False) -> Decision:
        facts = self.cam.facts()
        self.last_facts = facts
        if facts.usb_strings.get("serial"):
            self.serial = "".join(c for c in facts.usb_strings["serial"] if c.isalnum()) or "camera"
        d = decide(self.t, facts)
        if d.supported and d.model:
            self.model = d.model           # the card file name follows the body (GX85_V13.bin, not GX80_V13.bin)
        self.ui.log("facts: " + json.dumps({k: (v.hex() if isinstance(v, bytes) else v)
                                            for k, v in facts.__dict__.items()}, default=str))
        if not quiet:
            describe(self.ui, d, facts)
        if d.supported and self._modern() and hasattr(self.ui, "facts"):
            self.ui.facts([("相机", d.model), ("固件", d.profile["label"] if d.profile else "?"),
                           ("区域", d.area_name), ("电池", "已充满" if d.battery_ok else "未充满")])
        return d

    def _connect_and_check(self, why: str, first: bool = False, screen: Optional[dict] = None) -> Decision:
        if self._modern() and screen:
            self.ui.screen(**screen)
        else:
            self.ui.say(CONNECT if first else "用 USB 线连接相机并打开电源。")
            self._pause("相机开机后，")
        tries = 0
        while True:
            try:
                self._working("正在检查相机…", "读取型号、固件和电池信息。不会做任何更改。")
                return self.check()
            except InstallerError as e:
                if e.code != EXIT_START:
                    raise
                tries += 1
                self.ui.say(str(e).split("\n  (detail")[0])
                notfound = "not found" in str(e) or "没有找到相机" in str(e)
                if tries == 1 and notfound:
                    self.ui.say(SERVICE_START)
                if self.dry_run or tries > 5:
                    raise
                if self._modern():
                    r = self.ui.screen(
                        key="notfound", icon="alert", style="warn", headline="连不上相机",
                        text=("电脑没有识别到相机。" if notfound else
                              str(e).split("\n  (detail")[0]),
                        actions=SERVICE_ACTIONS if notfound else
                        ["拔下 USB 线再插一次。", "关闭相机，再打开。"],
                        button="重试", secondary="停止")
                    if r != "primary":
                        raise
                elif not self.ui.ask_yes("现在就重试？", True):
                    raise

    # ------------------------------------------------------------ install
    def route(self, prof: dict) -> list[str]:
        name = self.route_name or prof["default_route"]
        if name not in prof["routes"]:
            raise InstallerError(f"未知的更新路线 {name!r}；请从以下选择一个：{', '.join(prof['routes'])}")
        if name != prof["default_route"]:
            self.ui.warn(f"更新路线 '{name}'：{prof['routes'][name]['note']}")
        return list(prof["routes"][name]["packages"])

    @staticmethod
    def remaining(prof: dict, route: list[str], state: str) -> list[str]:
        if state == "stock":
            return route
        if state == "keyed":
            keyed_idx = [i for i, p in enumerate(route) if prof["packages"][p]["result_state"] == "keyed"]
            return route[keyed_idx[-1] + 1:] if keyed_idx else [p for p in route
                                                                 if prof["packages"][p]["result_state"] == "installed"]
        return []

    def preflight(self, prof: dict, route: list[str]) -> None:
        """Offline: the project packages for this firmware, the test file, the key and the RAM-key tool."""
        if self.demo:
            self.ui.say("(演示) 现在会从 Panasonic 的官方文件构建项目固件包。")
            self.ui.ask_file("(演示) 真实安装时需要在这里选择 Panasonic 官方固件文件。"
                             "随便选一个文件也可以，或者不选。", prof["official_package"]["name"],
                             prof["official_package"].get("download_site", ""))
            return
        for name in route:
            if not package_path(prof, name).is_file():
                self.build_missing(prof, name)
            verify_package(self.t, prof, name)
        cardmod.test_payload(prof)
        problems = []
        try:
            check_project_key(self.t)
        except InstallerError as e:
            problems.append(str(e))
        if problems:
            self.pending_key_problem = "\n".join(problems)

    def build_missing(self, prof: dict, name: str) -> None:
        """A project package file is missing: build it from Panasonic's official file if this computer can
        (Linux with the project's tools); otherwise say exactly what is missing."""
        from .package import build_package, rebuild_prerequisites
        out = package_path(prof, name)
        missing = rebuild_prerequisites()
        if missing:
            raise InstallerError(f"这个安装程序文件夹里缺少固件 {prof['label']} 对应的项目固件文件 {out.name}。"
                                 "修复方法：重新下载完整的安装程序（其中包含这个文件）。", EXIT_START)
        official = self._official_file(prof)
        self._working("正在准备固件文件…",
                      "正在用 Panasonic 的固件构建更新文件，大约需要半分钟。")
        self.ui.say(f"项目固件文件 {out.name}（安装程序的内部文件名，三个机身共用，不是卡上的名字）还不存在；"
                    f"正在用 Panasonic 官方固件 {prof['label']} 构建它（约半分钟）……")
        got = build_package(self.t, prof, name, out, self.runner, self.ui, official)
        if got and got != prof["packages"][name]["sha256"]:
            out.unlink()
            raise InstallerError(f"重新构建出的 {out.name} 与预期文件不一致，已将其删除。",
                                 EXIT_VERIFY)

    def _official_file(self, prof: dict) -> Optional[str]:
        """Where Panasonic's official firmware file is: found by itself in the usual places, otherwise the user is
        asked for it (a file chooser in the graphical installer). Returns the path to pass on, or None = default."""
        from .package import find_official, official_missing_text
        try:
            find_official(prof)
            return None
        except InstallerError as e:
            if e.code != EXIT_START or self.dry_run or not hasattr(self.ui, "ask_file"):
                raise
            first = e
        for _ in range(4):
            given = self.ui.ask_file(official_missing_text(prof), prof["official_package"]["name"],
                                     prof["official_package"].get("download_site", ""))
            if not given:
                raise first
            try:
                find_official(prof, given)
                return given
            except InstallerError as e:
                self.ui.say(str(e))
        raise first

    def run_wizard(self) -> int:
        """Ask what to do, then install NOVA or remove it (back to Panasonic firmware)."""
        if self.mode == "uninstall":
            return self.uninstall()
        if self.mode == "install":
            return self.install()
        if self._modern():
            r = self.ui.screen(
                key="mode", icon="info", headline="你想做什么？",
                text="在相机上安装 NOVA，或者卸载它并恢复 Panasonic 官方固件。",
                button="安装 NOVA", secondary="卸载 NOVA（恢复 Panasonic 官方固件）")
            return self.uninstall() if r == "secondary" else self.install()
        if not self.dry_run and self.ui.ask_yes("卸载 NOVA 并恢复 Panasonic 官方固件？（选否 = 安装 NOVA）",
                                                False):
            return self.uninstall()
        return self.install()

    # --------------------------------------------------------------- remove NOVA / back to stock
    UNINSTALL_DISCLAIMER = [
        "这会卸载 NOVA，并把 Panasonic 自己的固件放回去。非官方社区项目，没有任何担保。",
        "相机会重写一次固件。如果写入过程中断电，它可能再也无法开机，",
        "而且目前没有已知的修复方法。请保持电量充足的电池在位，",
        "在相机自行重启之前不要碰任何东西。",
    ]

    def uninstall(self) -> int:
        if self._modern():
            r = self.ui.screen(
                key="uninstall-risk", icon="alert", style="warn", headline="卸载 NOVA",
                text=" ".join(self.UNINSTALL_DISCLAIMER), button="我已了解，继续", secondary="取消",
                checkbox="我的相机电池已充满电，我接受这个风险。")
            if r != "primary":
                raise InstallerError("已按你的要求停止，没有再做其他操作。", EXIT_ABORTED)
        else:
            self.ui.box(self.UNINSTALL_DISCLAIMER)
            if not self.dry_run:
                self.ui.require_yes("卸载 NOVA 并恢复 Panasonic 官方固件？")
        self.phase_names = ["连接", "准备存储卡", "卸载", "完成"]
        self.steps_total = 4
        self._step("连接并检查相机", phase=0)
        d = self._connect_and_check("first check", first=True, screen=dict(
            key="connect", icon="usb", headline="连接你的相机",
            actions=["把 USB 线插到相机上，另一头直接插在这台电脑上（不要经过集线器）。",
                     "把模式拨盘转到 P。", "打开相机电源。"],
            button="相机已连接并开机"))
        if not d.supported:
            self.result_line = "未完成：这台相机不能使用（见上面的“问题”）。没有做任何更改。"
            return d.exit_code
        prof = d.profile
        if d.state == "stock":
            self.ui.say("这台相机已经是 Panasonic 官方固件：没有安装 NOVA，不需要卸载。")
            self.result_line = "完成：相机已经是 Panasonic 官方固件（没有安装 NOVA）。"
            return EXIT_OK
        if d.state not in ("installed", "keyed"):
            self.ui.say(f"已停止：相机处于安装程序无法识别的状态（{STATE_TEXT.get(d.state, d.state)}）。"
                        "没有做任何更改。")
            return self._stop(EXIT_VERIFY, "相机处于未知状态")
        # the restore package (official content, project-signed) is accepted because the project key is in flash
        name = prof["restore_package"]
        if not self.demo:
            if not package_path(prof, name).is_file():
                self.build_missing(prof, name)
            verify_package(self.t, prof, name)

        self._step("准备用于卸载 NOVA 的存储卡", phase=1)
        self.prepare_card(prof, "restore", model=d.model)

        self._step("把 Panasonic 官方固件放回去", phase=2)
        if not self._modern():
            self.ui.say("把卡放进相机。取出电池，等 10 秒，再装回去（电池必须充满电）。")
        d = self._connect_and_check("pre-update check", screen=dict(
            key="uninstall-prepare", icon="battery", headline="把相机准备好",
            text="存储卡已就绪，现在把它放回相机。",
            actions=["从电脑上取出 SD 卡（安装程序已安全弹出它）。"
                     if self.card_ejected else "从电脑上弹出 SD 卡（右键点击，然后选“弹出”）。",
                     "把卡放进相机。",
                     "取出电池，等 10 秒，再装回去。电池必须充满电。",
                     "打开相机（模式拨盘在 P），并插上 USB 线。"],
            button="相机已准备好"))
        if not d.supported or d.state not in ("installed", "keyed"):
            self.ui.say(f"已停止：相机不在预期状态（{STATE_TEXT.get(d.state, d.state)}）。")
            return self._stop(EXIT_VERIFY, "相机发生了意外变化")
        if not d.battery_ok:
            self.ui.say("已停止：电池没有充满电。请把电池完全充满后再重新开始。没有做任何更改。")
            return self._stop(EXIT_REFUSED, "电池没有充满电")
        if self._modern():
            asked = self.ui.screen(
                key="uninstall-playback", icon="camera", headline="打开更新询问",
                text="相机现在应该会提示是否更新固件。先不要回答它。",
                actions=["按下相机上的 PLAYBACK 按键。",
                         "相机屏幕上会出现是否更新固件的问题。",
                         "如果什么都没发生：先拔掉 USB 线（这一步不需要它），再按一次 PLAYBACK。"],
                button="是的，我看到这个问题了", secondary="没有，什么都没发生") == "primary"
        else:
            self.ui.say("按下相机上的 PLAYBACK 按键。相机应该会询问是否更新固件。")
            asked = self._yes("相机是否询问是否更新固件？", True)
        if not asked:
            self.ui.say("关闭相机；没有做任何更改。请重新开始。")
            return self._stop(EXIT_VERIFY, "相机没有提示更新")
        if self._modern():
            r = self.ui.screen(
                key="uninstall-confirm", icon="chip", style="warn", lock=True, headline="把 Panasonic 官方固件放回去",
                text="相机现在会用 Panasonic 的固件重写自己。这需要几分钟。如果出现错误，"
                     "或者进度条提前停住，相机会保留当前的固件。",
                actions=["在相机上选择“是”，然后按 MENU/SET。",
                         "进度条会慢慢填满，需要几分钟。",
                         "等到相机自行重启。"],
                button="相机已自行重启", secondary="出现了其他情况",
                checkbox="我明白：在相机自行重启之前，我不会关机、不会打开电池仓或卡仓，也不会碰线缆。")
            seen = "" if r == "primary" else (self.ui.ask_text("你在相机上看到了什么？") or "其他情况")
        else:
            self.ui.box(["在相机上选择“是”。在它自行重启之前不要碰任何东西。"])
            seen = self.ui.ask_text("进度条结束后你看到什么，或者输入 OK：") if not self.dry_run else ""
        if seen and seen.strip().lower() not in ("ok", "done", "y", "yes", "好", "完成", "正常"):
            return self._stop(EXIT_VERIFY, "更新没有正常结束")
        if (self.dry_run or self.demo) and hasattr(self.cam, "simulate_flash"):
            self.cam.simulate_flash("stock")
        self._step("检查相机", phase=3)
        d = self._connect_and_check("post-update check", screen=dict(
            key="uninstall-after", icon="usb", headline="重新连接相机",
            text="这一步检查 Panasonic 官方固件是否已经恢复。",
            actions=["把 USB 线重新插上。",
                     "不要按 PLAYBACK。"],
            button="相机已开机并连接"))
        if not d.supported or d.state != "stock":
            self.ui.say(f"已停止：更新之后相机没有回到 Panasonic 官方固件 "
                        f"（{STATE_TEXT.get(d.state, d.state)}）。")
            return self._stop(EXIT_VERIFY, "更新之后相机不是官方固件状态")
        self._save("NOVA 已卸载", done=True)
        self.next_steps = ["NOVA 已经移除。想再次使用 NOVA，运行这个安装程序并选择“安装”。",
                           "现在可以把卡取出来；相机会用 Panasonic 官方固件启动。"]
        self.result_line = "完成：NOVA 已卸载，相机已恢复为 Panasonic 官方固件 " + prof["label"] + "。"
        return EXIT_OK

    def install(self) -> int:
        if self._modern():
            r = self.ui.screen(
                key="risk", icon="alert", style="warn", headline="开始之前",
                text=" ".join(DISCLAIMER), button="我已了解，继续", secondary="取消",
                checkbox="我的相机电池已充满电，我接受这个风险。")
            if r != "primary":
                raise InstallerError("已按你的要求停止，没有再做其他操作。", EXIT_ABORTED)
        else:
            self.ui.box(DISCLAIMER)
            if not self.dry_run:
                self.ui.require_yes("你想继续吗？")
        last = self.progress.last() if self.progress else None
        if last and not last.get("done"):
            self.ui.say(f"上次安装程序停在这里：“{last['step']}”（{last['time']}）。现在会先查看相机，"
                        "然后从相机真正所处的状态继续。")

        self.steps_total = 0
        self._step("连接并检查相机", phase=0)
        d = self._connect_and_check("first check", first=True, screen=dict(
            key="connect", icon="usb", headline="连接你的相机",
            actions=["把 USB 线插到相机上，另一头直接插在这台电脑上（不要经过集线器）。",
                     "把模式拨盘转到 P。", "打开相机电源。"],
            button="相机已连接并开机"))
        if not d.supported:
            self.result_line = "未完成：这台相机不能使用（见上面的“问题”）。没有做任何更改。"
            return d.exit_code
        prof = d.profile
        installed_start = d.state == "installed"
        if installed_start:
            self.ui.say("这台相机已经安装了项目固件。不会再写入固件；安装程序只把剩下的部分做完"
                        "（存储卡）。")
            todo: list = []
            if d.loader_ok is False:
                self.loader_repair = True
        else:
            route = self.route(prof)
            self.preflight(prof, route)
            todo = self.remaining(prof, route, d.state)
        # steps: check, backup, 2 per flash (card + update), final check, card clean-up, region note
        self.steps_total = 1 + 1 + 2 * len(todo) + 3
        self.phase_names = (["连接", "备份"] + (["更新"] if len(todo) == 1 else
                            [f"更新 {k}" for k in range(1, len(todo) + 1)]) + ["完成"])
        self._phase(0)
        if not installed_start:
            self.ui.say(f"检测到固件 {prof['label']}：安装程序会使用 {prof['label']} 对应的项目固件。"
                        f"需要做 {len(todo)} 次固件更新。")
        if not d.area_tested:
            self.ui.say(f"注意：区域 {d.area_name} 还没有在这个安装程序上测试过；开发者的相机是区域 EG。"
                        "每一步之后的检查会告诉你是否有任何不同。")

        self._step("保存一份相机校准数据的副本（不会做任何更改）", phase=1)
        self.backup(prof)
        state = d.state
        for i, name in enumerate(todo, 1):
            state = self.flash(prof, name, state, i, len(todo))

        self._step("冷启动后的最终检查（不会做任何更改）", phase=self._last_phase())
        card_out = False
        if self.loader_repair:
            self._repair_loader_card(prof)
            card_out = True
        if todo or self.loader_repair:
            if not self._modern():
                self.ui.say("关闭相机。取出电池，等 10 秒，再装回去。"
                            + ("把卡放回相机。" if card_out else "让卡留在相机里。")
                            + "打开相机。")
            d = self._connect_and_check("cold-start check", screen=dict(
                key="final", icon="power", headline="最后一次重启",
                text="这一步检查冷启动之后一切是否都已就位。",
                actions=["关闭相机。"]
                + (["把 SD 卡放回相机。"] if card_out else [])
                + ["取出电池，等 10 秒，再装回去。",
                   "让 SD 卡留在相机里。" if not card_out else "确认卡已完全插好。",
                   "打开相机，并插上 USB 线。"],
                button="相机已开机并连接"))
        else:
            self.ui.say("相机在开始时已经检查过：固件已安装，SD 卡加载器工作正常。")
        if not (d.supported and d.state == "installed" and d.loader_ok):
            self.ui.say("已停止：冷启动之后相机状态不符合预期（见上文）。请保留日志；"
                        "不要再尝试更新相机。")
            return self._stop(EXIT_VERIFY, "最终检查失败")

        self._step("清理存储卡", phase=self._last_phase())
        self.final_card(prof, self.model)
        restricted = d.unrestricted is False
        self.region_step(restricted)
        self._save("安装完成", done=True)
        self.next_steps = ([("把 SD 卡放回相机" if self.card_ejected else
                             "安全弹出 SD 卡，再把它放回相机")
                            + "，然后开机。NOVA 会从卡上自行启动。"]
                           if self.nova_zip else
                           ["把 NOVA 文件放到 SD 卡上（见指南），然后放进相机并开机。"])
        if restricted:
            self.next_steps.append("可选：你的相机仍带有区域视频限制。REGION-UNLOCK.md 说明了如何解除它们。")
        self.result_line = (f"完成：{prof['label']} 的项目固件已安装。接下来："
                            + ("解除区域/视频限制（REGION-UNLOCK.md），然后 " if restricted else "")
                            + ("NOVA " + self.nova_zip.name + " 已经在卡上。 " if self.nova_zip else
                               "把 NOVA 文件放到卡上（指南“安装之后”一节）。 "))
        return EXIT_OK

    def _repair_loader_card(self, prof: dict) -> None:
        """The firmware is installed but the camera's SD loader could not run the test file. The usual cause is the
        file on the card (see cardmod.settle_card), so write it again, flush the card for real and check it."""
        self.ui.say("相机的 SD 卡加载器测试没有通过：现在重新检查存储卡，并再次写入测试文件。")
        if self._modern():
            self.ui.screen(
                key="repair", icon="card", style="warn", headline="再检查一次 SD 卡",
                text="固件已经安装好了。还有一项检查没有通过：相机无法从 SD 卡读取一个小的测试文件。"
                     "这项修复是安全的：安装程序会重新写入那个文件，确认它确实在卡上，"
                     "然后重启相机做检查。",
                button="继续")
        self.prepare_card(prof, "loader-test", model=self.model or None)

    def region_step(self, restricted: bool) -> None:
        """Manual, optional, never automated: the owner's service-menu procedure (dist/REGION-UNLOCK.md)."""
        self._step("区域 / 视频限制（手动，可选）", phase=self._last_phase())
        if restricted:
            self.ui.say("你的相机仍会应用区域视频限制（开发者的相机不会）。要解除它们，"
                        "请按 REGION-UNLOCK.md 里的服务菜单流程操作（由项目所有者编写）。"
                        "不做这一步，相机和 NOVA 也能正常使用，只是会带有区域限制。")
        else:
            self.ui.say("你的相机没有区域视频限制（和开发者的相机一样）。不需要做任何操作。")

    def _backup_from_ram(self, prof: dict, out: Path) -> bool:
        """Quick copy of the calibration: read the settings area from the camera's RAM (seconds). Returns False, after
        saying why, when it cannot be trusted, so that the slow word-by-word copy is used instead."""
        cr = prof.get("calibration_ram")
        if not cr:
            return False
        addr, n = h(cr["addr"]), int(cr["len"])
        try:
            self.cam.open()
            try:
                data = self.cam.read(addr, n)
            finally:
                self.cam.close()
        except InstallerError as e:
            self.ui.say("快速复制没有成功（" + str(e).split("\n")[0] + "），改用慢速方式。")
            return False
        man, model = parse_identity(data[0xBD40:0xBD70])
        if len(data) != n or man != "Panasonic" or not model or len(set(data)) < 3:
            self.ui.say("快速复制得到的内容不像相机的校准数据，改用慢速方式。")
            return False
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        out.with_suffix(".bin.json").write_text(json.dumps({
            "area": "0x20", "start_index": "0x0000", "words": n // 2, "bytes": n,
            "sha256": hashlib.sha256(data).hexdigest(), "path": str(out),
            "source": f"RAM copy of the settings area at 0x{0x80000000 + addr:08x}"}, indent=2) + "\n")
        self.ui.say(f"已保存：{out}")
        return True

    def backup(self, prof: Optional[dict] = None) -> None:
        bdir = paths.backup_dir() / self.serial
        out = bdir / "eep_area20.bin"
        if self.skip_backup:
            self.ui.warn("已跳过校准备份（--skip-backup）")
            return
        if self.demo:
            self.ui.say("(演示) 现在会把相机的校准数据复制到这台电脑。")
            self._working("正在保存安全副本…", "(演示) 不会从相机读取任何内容。")
            time.sleep(1.2)
            return
        if out.with_suffix(".bin.json").is_file():
            self.ui.say("这台相机的校准数据副本已经存在。")
            return
        self.ui.say("这一步会读取（不修改）相机的出厂校准数据，并保存到这台电脑上。"
                    "需要几分钟。请妥善保管这个文件。")
        if not self.dry_run:
            bdir.mkdir(parents=True, exist_ok=True)
        self._working("正在保存安全副本…",
                      "正在把相机的校准数据复制到这台电脑。相机上不会有任何更改。"
                      "请保持相机连接并处于开机状态。")
        if prof and not self.dry_run and self._backup_from_ram(prof, out):
            return
        self._working("正在保存安全副本…",
                      "正在把相机的校准数据复制到这台电脑。相机上不会有任何更改。"
                      "这一步需要几分钟：请保持相机连接并处于开机状态。")
        if not self.dry_run and hasattr(self.ui, "progress_file"):
            self.ui.progress_file(out, 49152)
        rc = self.runner.run("backup", ["0x20", "0", "24576", str(out), "--resume"])
        if rc != 0:
            raise InstallerError("校准数据副本没能完成。相机上没有任何更改。请重新运行安装程序："
                                 "它会从停止的地方继续。", EXIT_VERIFY)
        if not self.dry_run:
            data = out.read_bytes()
            man, model = parse_identity(data[0xBD40:0xBD70])
            if len(data) != 49152 or man != "Panasonic":
                raise InstallerError(f"校准数据副本看起来不对（{len(data)} 字节，{man} {model}）。",
                                     EXIT_VERIFY)
            self.ui.say(f"已保存：{out}")

    def _find_card(self) -> Path:
        if self.card is not None:
            return self.card
        if self.dry_run:
            return None
        modern = self._modern()
        card_in = dict(key="card-in", icon="card", headline="把 SD 卡插到这台电脑上",
                       text="安装程序要准备更新用的存储卡。",
                       actions=["关闭相机。", "从相机里取出 SD 卡。",
                                "把它插到这台电脑的读卡器里。"],
                       button="卡已经插到电脑上")
        card_missing = dict(key="card-missing", icon="alert", style="warn", headline="找不到这张卡",
                            text="请确认卡已经推到底，完全插进读卡器。",
                            actions=["如果卡是新的，请先在相机里格式化（MENU › Setup › Format），"
                                     "并拍一张照片。", "然后重新插到这台电脑上。"],
                            button="重试")
        if self.demo:
            if modern:
                self.ui.screen(**card_in)
                if hasattr(self.ui, "select"):
                    self.ui.select(key="card-pick", icon="card", headline="哪一张是你的相机 SD 卡？",
                                   text=self.CARD_PICK_TEXT, button="使用这张卡", secondary="刷新列表",
                                   options=["LUMIX：58 GB 卡，剩余 58 GB，1 张照片，exfat (/run/media/you/LUMIX)",
                                            "BACKUP：931 GB 卡，剩余 120 GB，412 张照片，exfat (/run/media/you/BACKUP)"])
            else:
                self.ui.say("关闭相机。从相机里取出 SD 卡，插到这台电脑的读卡器上。")
                self._pause("卡插到电脑上之后，")
            return Path("DEMO-CARD")
        if not modern:
            self.ui.say("关闭相机。从相机里取出 SD 卡，插到这台电脑的读卡器上。")
        missing = False
        for _ in range(10):
            if modern:
                self.ui.screen(**(card_missing if missing else card_in))
            else:
                self._pause("卡插到电脑上之后，")
            self._working("正在查找存储卡…")
            cards = self.card_finder()
            if modern and cards and hasattr(self.ui, "select"):
                picked = self._pick_card(cards)
                if picked is not None:
                    self.ui.say(f"已选择卡：{picked}")
                    return picked
                missing = True
                continue
            if len(cards) == 1:
                self.ui.say(f"已找到卡：{cards[0]}")
                return cards[0]
            if len(cards) > 1:
                if modern and hasattr(self.ui, "choose"):
                    k = self.ui.choose("哪一张是相机的卡？", [str(c) for c in cards])
                    if 0 <= k < len(cards):
                        return cards[k]
                    continue
                for i, c in enumerate(cards, 1):
                    self.ui.say(f"  {i}. {c}")
                ans = self.ui.ask_text("找到了几张卡。请输入相机那张卡的编号：")
                if ans.isdigit() and 1 <= int(ans) <= len(cards):
                    return cards[int(ans) - 1]
                continue
            missing = True
            if not modern:
                self.ui.say("没有找到相机的卡。请确认卡已经完全插进读卡器。如果卡是新的，"
                            "请先在相机里格式化（MENU > Setup > Format）并拍一张照片。")
        return self._stop(EXIT_START, "没有找到相机的存储卡")

    CARD_PICK_TEXT = ("从列表里选出那张卡，并核对它的名称和容量。安装程序只会写入你在这里选中的卡。")

    def _pick_card(self, cards) -> Optional[Path]:
        """The user always chooses the card from a list (even when there is only one), with what is needed to
        recognise it, so that a disk other than the camera's card can never be picked by mistake. None = nothing
        suitable to offer."""
        while True:
            infos = cardmod.candidate_cards(lambda: cards)
            if not infos:
                return None
            r = self.ui.select(key="card-pick", icon="card", headline="哪一张是你的相机 SD 卡？",
                               text=self.CARD_PICK_TEXT, button="使用这张卡", secondary="刷新列表",
                               options=[cardmod.card_label(i) for i in infos])
            if isinstance(r, int) and 0 <= r < len(infos):
                return Path(infos[r]["path"])
            cards = self.card_finder()                      # "Refresh the list"

    def prepare_card(self, prof: dict, purpose: str, model: Optional[str] = None) -> None:
        """Write the card for `purpose`. `model` is the camera's own model name (DMC-GX85): Panasonic ships the same
        firmware bytes under a name per body and a camera only reacts to its own, so the name must follow the camera."""
        card = self._find_card()
        if self.demo:
            self.ui.say(f"(演示) 现在会准备存储卡（{purpose}）；不会写入任何内容。")
            self._working("正在准备 SD 卡…", "(演示) 不会写入任何内容。")
            time.sleep(1.2)
            if not self._modern():
                self.ui.say("请安全弹出卡（电脑上选“弹出”/“安全删除”），然后把它放回相机。")
            return
        if card is None:
            writes, _ = cardmod.plan_files(self.t, prof, purpose, model)
            if purpose == "final":
                self.ui.say(f"  [演练] 最终存储卡：{cardmod.card_file_name(prof, model)} 和测试文件 GX80LDR.BIN 移到 GX80HOLD/"
                            + (f"，然后安装 NOVA 发行版 {self.nova_zip.name}" if self.nova_zip else ""))
            else:
                self.ui.say(f"  [演练] {purpose} 的存储卡布局：" + ", ".join(w[0] for w in writes)
                            + " 放在卡的根目录；根目录里的其他文件都移到 GX80HOLD/")
            return
        self._working("正在把 NOVA 放到卡上…" if purpose == "final" else "正在准备 SD 卡…",
                      "正在复制并校验文件。请不要取出卡。")
        self.ui.log(f"card [{purpose}] model={model or '-'} -> {cardmod.card_file_name(prof, model)}")
        cardmod.prepare(self.t, prof, card, purpose, self.ui, dry_run=self.dry_run,
                        nova_zip=self.nova_zip if purpose == "final" else None, confirm=False, model=model)
        self.card_ejected = (not self.dry_run) and cardmod.LAST_SETTLE == "ejected"
        if not self.dry_run and not self._modern():
            self.ui.say("卡已经弹出：请把它取出来，放回相机。" if self.card_ejected
                        else "请安全弹出卡（电脑上选“弹出”/“安全删除”），然后把它放回相机。")

    def _ram_key(self, prof: dict) -> int:
        self._working("正在准备相机…",
                      "正在为项目的更新解锁相机。这是临时的：取出电池后就会消失。")
        if self.demo:
            self.ui.say("(演示) 现在会把项目密钥写入相机的 RAM。")
            if hasattr(self.cam, "simulate_ram_key"):
                self.cam.simulate_ram_key()
            return 0
        if self.ram_key_fn is not None:
            return self.ram_key_fn(prof)
        tool = prof["ram_key"]["tool"]
        root = paths.repo_root()
        script_ok = (root / "decrypted_v12" / "program.plaintext.bin").is_file() and (root / "dumps").is_dir()
        if tool == "script" and (script_ok or self.dry_run):
            return self.runner.run("pubkey", ["--apply", "--key", str(root / self.t.key_path)])
        if self.dry_run:
            self.ui.say("  [演练] 会把项目密钥写入相机的 RAM（内置方式，与 gx80_pubkey_patch.py 相同）")
            return 0
        from .camera import ram_key_apply_builtin
        return ram_key_apply_builtin(self.cam, self.t, prof, self.ui)

    def flash(self, prof: dict, name: str, state: str, i: int, n: int) -> str:
        pkg = prof["packages"][name]
        need_key = state == "stock"
        target = pkg["result_state"]
        if need_key and self.pending_key_problem:
            raise InstallerError(self.pending_key_problem, EXIT_START)

        self._step(f"为第 {i} 次（共 {n} 次）固件更新准备存储卡", phase=1 + i)
        self.prepare_card(prof, f"flash:{name}", model=self.model or None)

        self._step(f"第 {i} 次固件更新（共 {n} 次）", phase=1 + i)
        if not self._modern():
            self.ui.say("把卡放进相机。取出电池，等 10 秒，再装回去（电池必须充满电）。")
        d = self._connect_and_check("pre-update check", screen=dict(
            key=f"prepare-{i}", icon="battery", headline="把相机准备好",
            text="存储卡已就绪，现在把它放回相机。",
            actions=["从电脑上取出 SD 卡（安装程序已安全弹出它）。"
                     if self.card_ejected else "从电脑上弹出 SD 卡（右键点击，然后选“弹出”）。",
                     "把卡放进相机。",
                     "取出电池，等 10 秒，再装回去。电池必须充满电。",
                     "打开相机（模式拨盘在 P），并插上 USB 线。"],
            button="相机已准备好"))
        if not d.supported or d.state != state:
            self.ui.say(f"已停止：相机不在预期状态（{STATE_TEXT.get(d.state, d.state)}）。")
            return self._stop(EXIT_VERIFY, "相机发生了意外变化")
        if not d.battery_ok:
            self.ui.say("已停止：电池没有充满电。请把电池完全充满（直到充电指示灯熄灭），"
                        "然后重新启动安装程序。没有做任何更改。")
            return self._stop(EXIT_REFUSED, "电池没有充满电")

        if self._modern():
            asked = self.ui.screen(
                key=f"playback-{i}", icon="camera", headline="打开更新询问",
                text="相机现在应该会提示是否更新固件。先不要回答它。",
                actions=["按下相机上的 PLAYBACK 按键。",
                         "相机屏幕上会出现是否更新固件的问题。"],
                button="是的，我看到这个问题了", secondary="没有，什么都没发生") == "primary"
        else:
            self.ui.say("按下相机上的 PLAYBACK 按键。相机应该会询问是否更新固件。"
                        "现在先不要在相机上回答。")
            asked = self._yes("相机是否询问是否更新固件？", True)
        if not asked:
            self.ui.say("关闭相机；没有做任何更改。卡可能没有正确复制：请重新启动安装程序。")
            return self._stop(EXIT_VERIFY, "相机没有提示更新")

        if self._modern():
            r = self.ui.screen(
                key=f"confirm-{i}", icon="chip", style="danger",
                headline=("准备第 %d 次更新（共 %d 次）" % (i, n)) if n > 1 else "准备更新",
                text=("相机现在会重写它的固件。这需要几分钟。 "
                      + ("首先安装程序会通过 USB 解锁相机（临时性的：取出电池就会恢复）。 "
                         if need_key else "")
                      + "如果出现错误，或者进度条提前停住，相机会保留旧固件。"),
                button="开始更新", secondary="取消",
                checkbox="我明白：在相机自行重启之前，我不会关机、不会打开电池仓或卡仓，也不会碰线缆。")
            if r != "primary":
                raise InstallerError("已按你的要求停止，这一步没有写入任何内容。", EXIT_ABORTED)
        else:
            self.ui.box([f"固件更新 {i}（共 {n} 次）"]
                        + (["首先安装程序会通过 USB 把项目密钥写入相机的内存",
                            "（只写内存；取出电池就会恢复）。"] if need_key else [])
                        + ["然后相机会重写它的固件。这需要几分钟。",
                           "在它自行重启之前：不要关机，不要打开",
                           "电池仓或卡仓，不要碰线缆。"])
            self._confirm("UPDATE", "开始更新",
                          "如果出现错误，或者进度条提前停住，相机会保留旧固件：关机再开机，"
                          "然后重新运行安装程序。如果相机再也无法开机，请不要再反复尝试；"
                          "把日志文件发出来。")
        if need_key:
            rc = self._ram_key(prof)
            if rc != 0:
                self.ui.say("已停止：准备步骤失败。在相机上选择“否”，关机并取出电池。"
                            "没有向固件写入任何内容。")
                return self._stop(EXIT_WRITE if rc == 1 else EXIT_VERIFY, "相机无法准备好")
            if self.dry_run and hasattr(self.cam, "simulate_ram_key"):
                self.cam.simulate_ram_key()
        elif not self._modern():
            self.ui.say("现在拔掉 USB 线（这次更新不需要它）。")
        if not self._modern():
            self.ui.say("现在在相机上选择“是”，然后按 MENU/SET。")
        wait_msg = ("等到进度条走满、相机自行重启为止。如果出现了其他情况，"
                    "请输入你看到的内容。")
        if self._modern():
            r = self.ui.screen(
                key=f"update-{i}", icon="chip", style="warn", lock=True, headline="在相机上开始更新",
                text="在相机自行重启之前，请不要关机、不要打开电池仓或卡仓，也不要碰线缆。",
                actions=([] if need_key else ["拔掉 USB 线（这次更新不需要它）。"])
                + ["在相机上选择“是”，然后按 MENU/SET。",
                   "进度条会慢慢填满，需要几分钟。",
                   "等到相机自行重启。"],
                button="相机已自行重启", secondary="出现了其他情况")
            seen = "" if r == "primary" else (self.ui.ask_text("你在相机上看到了什么？") or "其他情况")
        elif self.dry_run:
            seen = self._pause(wait_msg)
        elif hasattr(self.ui, "wait_update"):
            seen = self.ui.wait_update(wait_msg)
        else:
            seen = self.ui.ask_text(wait_msg + " 完成后按回车。")
        if seen and seen.strip().lower() not in ("ok", "done", "y", "yes", "好", "完成", "正常"):
            self.ui.say("你报告了意外情况。如果进度条还在动，请不要动相机，等它停下来。")
            return self._stop(EXIT_VERIFY, "更新没有正常结束")
        if (self.dry_run or self.demo) and hasattr(self.cam, "simulate_flash"):
            self.cam.simulate_flash(target)
        self._save(f"第 {i} 次固件更新（共 {n} 次）已完成（由用户确认）")

        if not self._modern():
            self.ui.say("现在不要按 PLAYBACK（相机会再次提示更新；如果出现，选择“否”）。"
                        "如果电脑显示 USB 错误，请拔下再插上。")
        d = self._connect_and_check("post-update check", screen=dict(
            key=f"after-{i}", icon="usb", headline="重新连接相机",
            text="快好了。这一步检查更新是否成功。",
            actions=["保持 USB 线插着。" if need_key else "把 USB 线重新插上。",
                     "不要按 PLAYBACK：相机会再次提示更新（如果出现，选择“否”）。"],
            button="相机已开机并连接"))
        if not d.supported or d.state != target:
            return self._stop(EXIT_VERIFY, "更新之后相机状态不符合预期")
        if target == "installed" and not d.loader_ok:
            self.ui.say("注意：相机的 SD 卡加载器测试还没有通过。固件已安装；最后会检查存储卡"
                        "并重复这项测试。")
            self.loader_repair = True
        self.ui.say(f"第 {i} 次更新已检查：正常。")
        return target

    def _stop(self, code: int, what: str):
        self._save(f"已停止：{what}")
        raise InstallerError(f"安装已停止：{what}。", code)

    def final_card(self, prof: dict, model: Optional[str] = None) -> None:
        self.choose_nova(prof)
        self.prepare_card(prof, "final", model=model)

    NOVA_PICK_TEXT = ("安装程序本身不带 NOVA 发行版：发行版比安装程序更新得快，所以它单独发布。"
                      "如果你手上有 NOVA 发行包（NOVA-<版本>.zip），现在就选中它，安装程序会把它和固件一起放到"
                      "这张卡上；也可以跳过，之后随时把它复制到卡上。")

    def choose_nova(self, prof: dict) -> None:
        """Which NOVA release goes on the card. The installer ships none, so the release is chosen here (the app
        opens a file picker); the question may be skipped and the release copied to the card by hand later."""
        if self.nova_zip is not None:
            return
        if self.dry_run:
            self.ui.say("  [演练] 这里会让你选择 NOVA 发行包（可以跳过）。")
            return
        for _ in range(3):
            ans = self.ui.ask_file(
                "把 NOVA 发行包（NOVA-*.zip）的路径输入到这里，然后按回车；直接回车 = 暂时不放 NOVA。",
                hint="NOVA-*.zip", headline="要把哪个 NOVA 发行版放到卡上？",
                body=self.NOVA_PICK_TEXT, skip="暂时不放 NOVA", icon="card")
            ans = (ans or "").strip().strip("\"'").strip()
            if not ans:
                self.ui.say("卡上不会放 NOVA 发行版。安装完成后可以随时把它复制到卡上（指南“安装之后”一节）。")
                return
            p = Path(ans).expanduser()
            if not p.is_file():
                self.ui.say(f"问题：找不到文件 {p}。请选中安装程序发给你的 NOVA 发行包（.zip）。")
                continue
            try:
                cardmod.nova_archive_ok(p)          # a stale manifest is refused here, before the card is touched
                cardmod.nova_release_matches(prof, p)      # early, readable error; the card step checks again
            except InstallerError as e:
                self.ui.say(f"问题：{e}")
                continue
            self.nova_zip = p
            self.ui.say(f"会把这个发行版放到卡上：{p.name}")
            return
        # never leave the user in a loop of file pickers: the card step works without a release too
        self.ui.say("问题：没有选到可用的 NOVA 发行包，这一步先不放 NOVA。安装完成后可以随时把它复制到卡上。")

    # ------------------------------------------------------------ verify
    def verify(self, already: Optional[Decision] = None) -> int:
        d = already or self.check()
        if not d.supported:
            self.result_line = "未完成：无法检查相机（见上面的“问题”）。"
            return d.exit_code
        if d.state != "installed":
            self.result_line = f"未安装：相机的状态是 {STATE_TEXT.get(d.state, d.state)}。"
            return EXIT_VERIFY
        st = self.last_facts.loader_status if self.last_facts else None
        extra = "" if d.loader_ok else (f"（加载器：opened={st[0] == 0}，tries={st[3]}）" if st else "")
        region = {True: " 相机没有区域视频限制。",
                  False: " 相机仍带有区域视频限制（见 REGION-UNLOCK.md）。",
                  None: ""}[d.unrestricted]
        self.result_line = "完成：项目固件已安装" + extra + "。" + region
        return EXIT_OK
