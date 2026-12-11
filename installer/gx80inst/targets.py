"""Supported-target data (data/targets.json) and the read-only decision: is this camera a supported target,
and in which installation state is it?  No camera access here: the decision works on CameraFacts."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import EXIT_OK, EXIT_REFUSED, EXIT_VERIFY, InstallerError

HEX64 = set("0123456789abcdef")


def h(v) -> int:
    return int(v, 0) if isinstance(v, str) else int(v)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _is_sha(s) -> bool:
    return isinstance(s, str) and len(s) == 64 and set(s) <= HEX64


def card_file_name(prof: dict, model: Optional[str] = None) -> str:
    """The firmware file name the camera looks for on the card. Panasonic ships the same bytes under a name per body
    (`GX80_V13.bin`, `GX85_V13.bin`, `GX7M2V13.bin`), and a camera only reacts to the name of its own body: a GX85
    with `GX80_V13.bin` on the card shows no update question at all. `model` is the name read from the camera
    (`DMC-GX85`); without it the profile's default (GX80) is used."""
    names = prof.get("card_names") or {}
    if model and model in names:
        return names[model]
    return prof["card_name"]


class Targets:
    def __init__(self, data: dict, source: str = "?"):
        self.data = data
        self.source = source
        self.validate()

    @classmethod
    def load(cls, path: Path) -> "Targets":
        try:
            return cls(json.loads(Path(path).read_text(encoding="utf-8")), str(path))
        except (OSError, ValueError) as e:
            raise InstallerError(f"cannot read target data {path}: {e}") from None

    # ---------------------------------------------------------------- validation
    def validate(self) -> None:
        d = self.data
        err = []
        if d.get("format") != 1:
            err.append("format must be 1")
        if not _is_sha(d.get("project_key", {}).get("public_key_le", "")[:64]) or \
                len(d.get("project_key", {}).get("public_key_le", "")) != 128:
            err.append("project_key.public_key_le must be 128 hex chars")
        seen = set()
        for fw in d.get("firmware", []):
            vid = fw.get("id", "?")
            vw = h(fw["version_word"])
            if vw in seen:
                err.append(f"{vid}: duplicate version word")
            seen.add(vw)
            for name, p in fw.get("packages", {}).items():
                if not _is_sha(p.get("sha256")):
                    err.append(f"{vid}/{name}: bad sha256")
                if p.get("result_state") not in ("stock", "keyed", "installed"):
                    err.append(f"{vid}/{name}: bad result_state")
            for rname, r in fw.get("routes", {}).items():
                for p in r["packages"]:
                    if p not in fw.get("packages", {}):
                        err.append(f"{vid}: route {rname} names unknown package {p}")
            if fw.get("default_route") not in fw.get("routes", {}):
                err.append(f"{vid}: default_route missing")
            for bname, b in fw.get("blocks", {}).items():
                if bname.startswith("_"):
                    continue
                for k, v in b.items():
                    if k not in ("addr", "len") and not _is_sha(v):
                        err.append(f"{vid}: block {bname}.{k} is not a sha256")
            for a, v in fw.get("samples", {}).items():
                if not a.startswith("_") and not _is_sha(v):
                    err.append(f"{vid}: sample {a} is not a sha256")
        for u in d.get("known_unsupported", []):
            if h(u["version_word"]) in seen:
                err.append(f"version {u['version_word']} is both supported and unsupported")
        if err:
            raise InstallerError("target data is invalid:\n  " + "\n  ".join(err))

    # ---------------------------------------------------------------- lookups
    @property
    def usb(self) -> tuple[int, int]:
        return h(self.data["usb"]["vid"]), h(self.data["usb"]["pid"])

    @property
    def version_word_addr(self) -> int:
        return h(self.data["version_word_addr"])

    @property
    def public_key_le(self) -> str:
        return self.data["project_key"]["public_key_le"]

    @property
    def key_path(self) -> str:
        return self.data["project_key"]["path"]

    def profile(self, version_word: int) -> Optional[dict]:
        for fw in self.data["firmware"]:
            if h(fw["version_word"]) == version_word:
                return fw
        return None

    def profile_by_id(self, fid: str) -> dict:
        for fw in self.data["firmware"]:
            if fw["id"] == fid:
                return fw
        raise InstallerError(f"no firmware profile {fid!r} in {self.source}")

    def unsupported(self, version_word: int) -> Optional[dict]:
        for u in self.data.get("known_unsupported", []):
            if h(u["version_word"]) == version_word:
                return u
        return None


# -------------------------------------------------------------------- facts and decision

@dataclass
class CameraFacts:
    """Everything the read-only check collects. Values are raw; None = not read."""
    usb_strings: dict = field(default_factory=dict)
    version_word: Optional[int] = None
    identity: Optional[bytes] = None              # words read from the settings area, little-endian bytes
    init_state: Optional[int] = None
    area_code: Optional[int] = None
    region_gate: Optional[int] = None
    pal_latch: Optional[int] = None
    hw_latch: Optional[int] = None
    battery_code: Optional[int] = None
    blocks: dict = field(default_factory=dict)    # name -> sha256 of the RAM block
    samples: dict = field(default_factory=dict)   # hex addr -> sha256
    loader_status: Optional[tuple] = None         # open_rc, bytes_read, ret, tries, cell
    payload_head: Optional[bytes] = None


@dataclass
class Decision:
    supported: bool
    state: str                 # stock | keyed | installed | unknown | n/a
    exit_code: int
    reasons: list = field(default_factory=list)   # why refused / problems (plain language)
    notes: list = field(default_factory=list)     # informational lines
    profile: Optional[dict] = None
    battery_ok: bool = False
    loader_ok: Optional[bool] = None
    region_released: Optional[bool] = None        # initial-settings state 0, as on the owner's camera
    unrestricted: Optional[bool] = None           # state 0 and PAL latch 0 (owner's effective video state)
    area_tested: Optional[bool] = None
    area_name: str = "?"
    model: str = "?"

    def summary(self) -> str:
        return ("支持" if self.supported else "不支持") + f"，状态：{STATE_TEXT.get(self.state, self.state)}"


def parse_identity(raw: bytes) -> tuple[str, str]:
    """Identity block: 'Panasonic' padded to 32 bytes, then the model name (GX80_MOD_STATUS.md step 2, word 0x5EA0)."""
    man = raw[:32].split(b"\0")[0].decode("ascii", "replace")
    model = raw[32:].split(b"\0")[0].decode("ascii", "replace")
    return man, model


def area_info(profile: dict, code: int) -> Optional[dict]:
    for k, v in profile["areas"]["known"].items():
        if h(k) == code:
            return dict(v, tested=k in profile["areas"]["tested"] or any(h(x) == code for x in profile["areas"]["tested"]))
    return None


def classify_state(profile: dict, facts: CameraFacts) -> str:
    b = profile["blocks"]
    key, hook, ldr = facts.blocks.get("key"), facts.blocks.get("hook"), facts.blocks.get("ldr")
    if key == b["key"]["official"] and hook == b["hook"]["official"] and ldr == b["ldr"]["official"]:
        return "stock"
    if key == b["key"]["custom"] and hook == b["hook"]["official"] and ldr == b["ldr"]["official"]:
        return "keyed"
    if key == b["key"]["custom"] and hook == b["hook"]["loader"] and ldr == b["ldr"]["loader"]:
        return "installed"
    return "unknown"


def check_loader_status(profile: dict, facts: CameraFacts) -> Optional[bool]:
    """True if the loader ran the project's test payload exactly as after the owner's third flash."""
    if facts.loader_status is None:
        return None
    e = profile["test_payload"]["expect"]
    open_rc, nread, ret, tries, cell = facts.loader_status
    return (open_rc == e["open_rc"] and nread == e["bytes_read"] and ret == h(e["ret"])
            and tries >= e["min_tries"] and cell == h(e["cell"]))


STATE_TEXT = {"stock": "Panasonic 官方固件，尚未安装任何东西",
              "keyed": "第一次更新已完成，第二次更新还没做",
              "installed": "已安装项目固件",
              "unknown": "已被改动，安装程序无法识别",
              "n/a": "不适用"}

UNKNOWN_VERSION = ("这台相机的固件版本字是 0x{v:04x}，安装程序无法识别。"
                   "修复：按常规方式把相机更新到 Panasonic 官方固件 1.3（Panasonic 支持网站；"
                   "MENU > Setup > Version Disp. 可查看版本），然后重新启动安装程序。")


def decide(t: Targets, facts: CameraFacts) -> Decision:
    if facts.version_word is None:
        return Decision(False, "n/a", EXIT_REFUSED, ["无法读取相机的固件版本。"])
    prof = t.profile(facts.version_word)
    if prof is None:
        u = t.unsupported(facts.version_word)
        return Decision(False, "n/a", EXIT_REFUSED, [u["message"] if u else UNKNOWN_VERSION.format(v=facts.version_word)])
    d = Decision(True, "unknown", EXIT_OK, profile=prof)
    d.notes.append(f"固件 {prof['label']}（版本字 0x{facts.version_word:04x}）")
    model_problem = False

    ident = prof["identity"]
    if facts.identity is None:
        d.reasons.append("无法读取相机型号。")
        model_problem = True
    else:
        man, model = parse_identity(facts.identity)
        d.model = model
        d.notes.append(f"型号：{man} {model}")
        if man != ident["manufacturer"] or model not in ident["models"]:
            d.reasons.append(f"这台相机报告自己是 '{man} {model}'。只支持 Panasonic DMC-GX80 / "
                             "DMC-GX85 / DMC-GX7MK2。")
            model_problem = True

    if facts.area_code is None:
        d.reasons.append("无法读取相机的区域代码。")
        model_problem = True
    else:
        a = area_info(prof, facts.area_code)
        if a is None:
            d.reasons.append(f"相机的区域代码 0x{facts.area_code:03x} 不在固件所列的范围里。"
                             "安装程序无法识别这台相机，不会去动它。")
            model_problem = True
        else:
            d.area_name, d.area_tested = a["name"], a["tested"]
            d.notes.append(f"区域：{a['name']}（代码 0x{facts.area_code:03x}，以 {a['model']} 销售）"
                           + ("" if a["tested"] else " - 尚未在本安装程序上测试过"))

    if facts.init_state is not None:
        d.region_released = facts.init_state == prof["unrestricted"]["init_state"]
        d.notes.append(f"初始设置状态 {facts.init_state} "
                       "（0 = 区域规则关闭，与开发者的相机相同；1 = 零售状态；2 = 服务模式）")
    if facts.pal_latch is not None and facts.init_state is not None:
        d.unrestricted = d.region_released and facts.pal_latch == prof["unrestricted"]["pal_latch"]
    if facts.hw_latch is not None:
        d.notes.append(f"硬件录制时长限制标志：{facts.hw_latch} "
                       "（0 = 由固件施加 29:59 限制，与开发者的相机相同；NOVA 会解除它）")

    bad = [a for a, want in prof["samples"].items() if not a.startswith("_") and facts.samples.get(a) != want]
    if bad:
        d.reasons.append(f"相机固件里有 {len(bad)} 处与 Panasonic 官方 {prof['label']} 不一致。"
                         "修复：取出存储卡，取出电池等 10 秒，再装回去，然后重试。"
                         "如果仍然出现，说明这台相机的固件被改动过，安装程序无法识别。")
    if facts.blocks.get("version") != prof["blocks"]["version"]["official"]:
        d.reasons.append("固件版本区域与 Panasonic 官方固件不一致。")

    d.state = classify_state(prof, facts)
    if d.state == "unknown":
        d.reasons.append("相机的固件已被改动，改动方式安装程序无法识别。"
                         "它不会去动这台相机。")
    d.loader_ok = check_loader_status(prof, facts) if d.state == "installed" else None

    bat = prof["battery"]
    if facts.battery_code is not None:
        d.battery_ok = facts.battery_code in bat["ok_codes"]
        d.notes.append(f"电池：{bat['meaning'].get(str(facts.battery_code), '未知')}")

    if d.reasons:
        d.supported = False
        d.exit_code = EXIT_REFUSED if model_problem else EXIT_VERIFY
    return d
