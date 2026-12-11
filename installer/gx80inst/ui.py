"""Console output, prompts and the log file. Everything shown or answered is also written to the log."""
from __future__ import annotations

import datetime as _dt
import os
import platform
import sys
import textwrap
import unicodedata
from pathlib import Path
from typing import Callable, Optional

from . import EXIT_ABORTED, InstallerError, __version__


def display_width(text: str) -> int:
    """Columns a line takes in a terminal: Chinese characters and full-width punctuation count as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


class UI:
    def __init__(self, log_path: Optional[Path] = None, input_fn: Callable[[str], str] = input,
                 out=None, width: int = 78):
        self.input_fn = input_fn
        self.out = out or sys.stdout
        self.width = width
        self.log_path = log_path
        self._log = None
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log = open(log_path, "a", encoding="utf-8")
            self.log(f"gx80 installer {__version__} | python {sys.version.split()[0]} | "
                     f"{platform.system()} {platform.release()} {platform.machine()} | argv {sys.argv[1:]}")

    # ------------------------------------------------------------------ log
    def log(self, msg: str) -> None:
        if self._log:
            ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for line in str(msg).splitlines() or [""]:
                self._log.write(f"{ts} {line}\n")
            self._log.flush()

    def close(self) -> None:
        if self._log:
            self._log.close()
            self._log = None

    # ------------------------------------------------------------------ output
    def say(self, msg: str = "") -> None:
        for para in str(msg).split("\n"):
            lines = textwrap.wrap(para, self.width, break_long_words=False, break_on_hyphens=False,
                                  subsequent_indent=" " * (len(para) - len(para.lstrip()))) or [""]
            for line in lines:
                print(line, file=self.out)
        self.out.flush()
        self.log(msg)

    def raw(self, msg: str) -> None:
        """Print without wrapping (tool output)."""
        print(msg, file=self.out)
        self.out.flush()
        self.log(msg)

    def title(self, msg: str) -> None:
        self.say("")
        self.say(msg)
        self.say("-" * min(display_width(msg), self.width))

    def warn(self, msg: str) -> None:
        self.say("警告：" + msg)

    def box(self, lines: list[str]) -> None:
        bar = "=" * self.width
        self.say(bar)
        for line in lines:
            self.say(line)
        self.say(bar)

    # ------------------------------------------------------------------ input
    def _ask(self, prompt: str) -> str:
        try:
            ans = self.input_fn(prompt + " ")
        except EOFError:
            ans = ""
        self.log(f"> {prompt} -> {ans!r}")
        return ans.strip()

    def ask_yes(self, prompt: str, default: bool = False) -> bool:
        hint = "[Y/n]" if default else "[y/N]"
        ans = self._ask(f"{prompt} {hint}").lower()
        if not ans:
            return default
        return ans in ("y", "yes")

    def require_yes(self, prompt: str) -> None:
        if not self.ask_yes(prompt):
            raise InstallerError("已按你的要求停止，没有再做其他操作。", EXIT_ABORTED)

    def require_word(self, word: str, what: str) -> None:
        """Explicit confirmation for a step that writes to the camera: the user must type `word`."""
        ans = self._ask(f"输入 {word} 并按回车来{what}（输入其他内容则停止）：")
        if ans != word:
            raise InstallerError(f"已停止：你没有输入 {word}。这一步没有写入任何内容。",
                                 EXIT_ABORTED)

    def ask_text(self, prompt: str) -> str:
        return self._ask(prompt)

    def pause(self, prompt: str = "完成后按回车。") -> None:
        self._ask(prompt)

    # ------------------------------------------------------------------ hooks a graphical front end overrides
    def wait(self, msg: str) -> str:
        """Wait for the user to do something physical (cable, card, battery). Returns the text typed, if any."""
        return self.ask_text(msg + " 然后按回车。")

    def wait_update(self, msg: str) -> str:
        """Wait while the camera rewrites its firmware. Returns "" when it finished normally, otherwise what the
        user reports."""
        return self.ask_text(msg + " 然后按回车。")

    def ask_file(self, prompt: str, hint: str = "", url: str = "", headline: str = "", body: str = "",
                 skip: str = "", icon: str = "chip") -> str:
        """Ask for the path of a file (the official Panasonic firmware, a NOVA release). Returns "" when none is given.
        `headline`/`body`/`skip` are only used by the graphical front end (screen title, explanation, skip button)."""
        return self.ask_text(prompt)

    def progress_file(self, path, total: int) -> None:
        """A long step is writing `path`, which will be `total` bytes long (progress display only)."""


def default_log_path(log_dir: Path, stage: str) -> Path:
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return log_dir / f"gx80-install-{stamp}-{stage}-{os.getpid()}.log"
