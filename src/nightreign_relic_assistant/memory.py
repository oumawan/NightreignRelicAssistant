from __future__ import annotations

import csv
import io
import subprocess
from dataclasses import dataclass
from typing import Callable, Iterable

from .domain import ConnectionResult, RelicSlot, SymbolStatus, positioned_effect_slots


EAC_PROCESS_NAMES = {"easyanticheat_eos.exe", "easyanticheat.exe"}
GAME_PROCESS_NAME = "nightreign.exe"
GAME_DATA_MAN_AOB = "48 8B 0D ?? ?? ?? ?? F3 48 0F 2C C0"
CS_GAITEM_AOB = "83 E5 07 48 8B 0D ?? ?? ?? ??"
GAITEM_INDEX_OFFSETS = (0x2F4, 0x2F8, 0x2FC, 0x300, 0x304, 0x308)
POSITIVE_OFFSETS = (0x18, 0x1C, 0x20)
NEGATIVE_OFFSETS = (0x40, 0x44, 0x48)


class EacDetectedError(RuntimeError):
    pass


class GameProcessNotFoundError(RuntimeError):
    pass


class RelicBackendUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ProcessInfo:
    name: str
    pid: int


@dataclass(frozen=True, slots=True)
class AobPattern:
    bytes_: bytes
    mask: list[bool]


def parse_aob_pattern(pattern: str) -> AobPattern:
    bytes_out = bytearray()
    mask: list[bool] = []
    for token in pattern.split():
        if "?" in token:
            bytes_out.append(0)
            mask.append(False)
        else:
            bytes_out.append(int(token, 16))
            mask.append(True)
    return AobPattern(bytes(bytes_out), mask)


def scan_aob(data: bytes, pattern: AobPattern) -> int | None:
    size = len(pattern.bytes_)
    if size == 0 or len(data) < size:
        return None
    for offset in range(0, len(data) - size + 1):
        for idx, expected in enumerate(pattern.bytes_):
            if pattern.mask[idx] and data[offset + idx] != expected:
                break
        else:
            return offset
    return None


def resolve_rip_relative(
    instruction_bytes: bytes,
    instruction_address: int,
    displacement_offset: int,
    instruction_end_offset: int,
) -> int:
    displacement = int.from_bytes(
        instruction_bytes[displacement_offset : displacement_offset + 4],
        "little",
        signed=True,
    )
    return instruction_address + instruction_end_offset + displacement


class WindowsProcessProvider:
    def __init__(
        self,
        process_iter: Callable[[list[str]], Iterable[object]] | None | object = ...,
        check_output: Callable[..., str] = subprocess.check_output,
    ) -> None:
        self._process_iter = process_iter
        self._check_output = check_output

    def snapshot(self) -> list[ProcessInfo]:
        psutil_rows = self._psutil_snapshot()
        if psutil_rows is not None:
            return psutil_rows
        return self._tasklist_snapshot()

    def process_names(self) -> list[str]:
        return [process.name for process in self.snapshot()]

    def find_process(self, name: str) -> int | None:
        target = name.lower()
        for process in self.snapshot():
            if process.name.lower() == target:
                return process.pid
        return None

    def _psutil_snapshot(self) -> list[ProcessInfo] | None:
        process_iter = self._process_iter
        if process_iter is None:
            return None
        if process_iter is ...:
            try:
                import psutil
            except ImportError:
                return None
            process_iter = psutil.process_iter

        rows: list[ProcessInfo] = []
        try:
            iterator = process_iter(["name", "pid"])
        except Exception:
            return None
        for process in iterator:
            try:
                info = process.info
                name = str(info.get("name") or "")
                pid = int(info.get("pid"))
            except (AttributeError, TypeError, ValueError):
                continue
            except Exception:
                continue
            if name:
                rows.append(ProcessInfo(name=name, pid=pid))
        return rows

    def _tasklist_snapshot(self) -> list[ProcessInfo]:
        try:
            output = self._check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True,
                encoding="utf-8",
                errors="ignore",
                **hidden_subprocess_kwargs(),
            )
        except (OSError, subprocess.SubprocessError):
            return []

        rows: list[ProcessInfo] = []
        for row in csv.reader(io.StringIO(output)):
            if len(row) < 2:
                continue
            try:
                rows.append(ProcessInfo(name=row[0], pid=int(row[1])))
            except ValueError:
                continue
        return rows


def hidden_subprocess_kwargs() -> dict:
    kwargs = {}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    if hasattr(subprocess, "STARTUPINFO"):
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        kwargs["startupinfo"] = startupinfo
    return kwargs


class NativeRelicBackend:
    def __init__(
        self,
        process_memory=None,
        symbols: dict[str, int | None] | None = None,
    ) -> None:
        self.pid: int | None = None
        self.pm = process_memory
        self.symbols = symbols or {"GameDataMan": None, "CSGaitem": None}

    def connect(self, pid: int) -> None:
        self.pid = pid
        try:
            import pymem
        except ImportError as exc:
            raise RelicBackendUnavailableError("需要安装 pymem 才能访问游戏内存。") from exc
        self.pm = pymem.Pymem()
        self.pm.open_process_from_id(pid)

    def scan_symbols(self) -> SymbolStatus:
        if self.pm is None:
            return SymbolStatus(connected=False, symbols=self.symbols.copy(), message="尚未连接游戏进程。")

        try:
            module = self._game_module()
            module_bytes = self.pm.read_bytes(module.lpBaseOfDll, module.SizeOfImage)
            game_data = self._scan_symbol(module_bytes, module.lpBaseOfDll, GAME_DATA_MAN_AOB, 3, 7)
            csgaitem = self._scan_symbol(module_bytes, module.lpBaseOfDll, CS_GAITEM_AOB, 6, 10)
            self.symbols = {"GameDataMan": game_data, "CSGaitem": csgaitem}
        except Exception as exc:
            return SymbolStatus(connected=True, symbols=self.symbols.copy(), message=f"符号扫描失败：{exc}")

        missing = [name for name, value in self.symbols.items() if value is None]
        if missing:
            return SymbolStatus(connected=True, symbols=self.symbols.copy(), message=f"未找到符号：{', '.join(missing)}")
        return SymbolStatus(connected=True, symbols=self.symbols.copy(), message="符号扫描完成。")

    def read_equipped_relics(self) -> list[RelicSlot]:
        self._ensure_ready()
        current_data, csgaitem = self._base_addresses()
        slots: list[RelicSlot] = []
        for slot_index in range(6):
            entry = self._entry_address_for_slot(slot_index, current_data, csgaitem)
            if entry is None:
                slots.append(RelicSlot(slot_index=slot_index, enabled=False))
                continue
            slots.append(
                RelicSlot(
                    slot_index=slot_index,
                    positives=[self._read_i32(entry + offset) for offset in POSITIVE_OFFSETS],
                    negatives=[self._read_i32(entry + offset) for offset in NEGATIVE_OFFSETS],
                )
            )
        return slots

    def write_equipped_relics(self, slots: list[RelicSlot]) -> None:
        self._ensure_ready()
        current_data, csgaitem = self._base_addresses()
        for slot in slots:
            if slot.slot_index < 0 or slot.slot_index >= 6:
                raise RelicBackendUnavailableError(f"无效遗物槽：{slot.slot_index}")
            entry = self._entry_address_for_slot(slot.slot_index, current_data, csgaitem)
            if entry is None:
                continue
            for value, offset in zip(positioned_effect_slots(slot.positives), POSITIVE_OFFSETS):
                self._write_i32(entry + offset, value)
            for value, offset in zip(positioned_effect_slots(slot.negatives), NEGATIVE_OFFSETS):
                self._write_i32(entry + offset, value)

    def _base_addresses(self) -> tuple[int, int]:
        game_data = self._read_ptr(self.symbols["GameDataMan"])
        current_data = self._read_ptr(game_data + 0x8)
        csgaitem = self._read_ptr(self.symbols["CSGaitem"])
        return current_data, csgaitem

    def _entry_address_for_slot(self, slot_index: int, current_data: int, csgaitem: int) -> int | None:
        item_index = self._read_i16(current_data + GAITEM_INDEX_OFFSETS[slot_index])
        if item_index < 0:
            return None
        entry = self._read_ptr(csgaitem + 0x8 + 0x8 * item_index)
        return entry or None

    def _ensure_ready(self) -> None:
        if self.pm is None:
            raise RelicBackendUnavailableError("尚未连接游戏进程。")
        if any(value is None for value in self.symbols.values()):
            status = self.scan_symbols()
            if any(value is None for value in status.symbols.values()):
                raise RelicBackendUnavailableError(status.message)

    def _game_module(self):
        import pymem.process

        return pymem.process.module_from_name(self.pm.process_handle, GAME_PROCESS_NAME)

    def _scan_symbol(
        self,
        module_bytes: bytes,
        module_base: int,
        aob: str,
        displacement_offset: int,
        instruction_end_offset: int,
    ) -> int | None:
        pattern = parse_aob_pattern(aob)
        offset = scan_aob(module_bytes, pattern)
        if offset is None:
            return None
        instruction = module_bytes[offset : offset + len(pattern.bytes_)]
        return resolve_rip_relative(instruction, module_base + offset, displacement_offset, instruction_end_offset)

    def _read_ptr(self, address: int | None) -> int:
        if address is None:
            raise RelicBackendUnavailableError("缺少内存符号地址。")
        return int.from_bytes(self.pm.read_bytes(address, 8), "little", signed=False)

    def _read_i16(self, address: int) -> int:
        return int.from_bytes(self.pm.read_bytes(address, 2), "little", signed=True)

    def _read_i32(self, address: int) -> int:
        return int.from_bytes(self.pm.read_bytes(address, 4), "little", signed=True)

    def _write_i32(self, address: int, value: int) -> None:
        self.pm.write_bytes(address, int(value).to_bytes(4, "little", signed=True), 4)


class MemoryAssistant:
    def __init__(
        self,
        process_provider: WindowsProcessProvider | None = None,
        backend: NativeRelicBackend | None = None,
    ) -> None:
        self.process_provider = process_provider or WindowsProcessProvider()
        self.backend = backend or NativeRelicBackend()
        self.connected_pid: int | None = None

    def connect_running(self) -> ConnectionResult:
        processes = self.process_provider.snapshot()
        eac_processes = sorted(process.name for process in processes if process.name.lower() in EAC_PROCESS_NAMES)
        if eac_processes:
            raise EacDetectedError(f"检测到 EAC 进程：{', '.join(eac_processes)}，无法连接。")
        pid = next((process.pid for process in processes if process.name.lower() == GAME_PROCESS_NAME), None)
        if pid is None:
            raise GameProcessNotFoundError("未找到 nightreign.exe。")

        self.backend.connect(pid)
        self.connected_pid = pid
        return ConnectionResult(pid=pid, process_name=GAME_PROCESS_NAME, message="已连接当前游戏进程。")

    def scan_symbols(self) -> SymbolStatus:
        return self.backend.scan_symbols()

    def read_equipped_relics(self) -> list[RelicSlot]:
        return self.backend.read_equipped_relics()

    def write_equipped_relics(self, slots: list[RelicSlot]) -> None:
        self.backend.write_equipped_relics(slots)
