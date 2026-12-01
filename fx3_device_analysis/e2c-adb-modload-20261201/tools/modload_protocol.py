"""Host-only fake model for the proposed MODLOAD ADB text protocol.

This is deliberately not linked into the E2c init or any boot image. It gives
the lead a deterministic oracle for reviewing the future command semantics.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

EEXIST = -17


def parse_modules_load(text: str) -> list[str]:
    modules = [line.strip() for line in text.splitlines()
               if line.strip() and not line.lstrip().startswith("#")]
    if not modules or any("/" in name or not name.endswith(".ko") for name in modules):
        raise ValueError("modules.load must contain .ko basenames")
    if len(set(modules)) != len(modules):
        raise ValueError("modules.load contains duplicate names")
    return modules


def parse_options(text: str) -> dict[str, str]:
    options: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split(maxsplit=2)
        if len(fields) != 3 or fields[0] != "options":
            raise ValueError(f"invalid modules.options line: {raw}")
        if fields[1] in options:
            raise ValueError(f"duplicate options for {fields[1]}")
        options[fields[1]] = fields[2]
    return options


@dataclass
class ModloadSession:
    modules: list[str]
    options: dict[str, str]
    emit: Callable[[str], None]
    cursor: int = 0
    done_emitted: bool = False

    @classmethod
    def from_files(cls, modules_path: Path, options_path: Path,
                   emit: Callable[[str], None]) -> "ModloadSession":
        return cls(parse_modules_load(modules_path.read_text()),
                   parse_options(options_path.read_text()), emit)

    def _done(self) -> None:
        if not self.done_emitted:
            self.emit(f"MODLOAD_DONE count={len(self.modules)}")
            self.done_emitted = True

    def next_one(self, loader: Callable[[str, str], int]) -> bool:
        """Load one stock-list entry; return False once the list is complete."""
        if self.cursor >= len(self.modules):
            self._done()
            return False
        index = self.cursor + 1
        name = self.modules[self.cursor]
        module = name.removesuffix(".ko")
        params = self.options.get(module, "")
        self.emit(f"MODLOAD_BEGIN index={index} name={name}")
        rc = loader(name, params)
        status = "already_loaded" if rc == EEXIST else ("loaded" if rc == 0 else "error")
        self.emit(f"MODLOAD index={index} name={name} rc={rc} status={status}")
        self.cursor += 1
        if self.cursor == len(self.modules):
            self._done()
        return True

    def run_command(self, command: str, loader: Callable[[str, str], int]) -> bool:
        """Handle exact builtins only. `loadall` never retries failed entries."""
        if command == "loadnext":
            return self.next_one(loader)
        if command == "loadall":
            while self.next_one(loader):
                pass
            return True
        return False


def stock_module_file(repo_root: Path) -> Path:
    return repo_root / "fx3_device_analysis/phase2-ufs-e4-20261130/candidate/modules.load"
