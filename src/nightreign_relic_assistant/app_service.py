from __future__ import annotations

from .domain import RelicSlot, SymbolStatus, ValidationReport
from .legality import LegalityChecker
from .memory import MemoryAssistant


class RelicAssistantService:
    def __init__(self, memory: MemoryAssistant, checker: LegalityChecker) -> None:
        self.memory = memory
        self.checker = checker

    def connect_game(self):
        result = self.memory.connect_running()
        return result, self.memory.scan_symbols()

    def scan_symbols(self) -> SymbolStatus:
        return self.memory.scan_symbols()

    def read_relics(self) -> list[RelicSlot]:
        return self.memory.read_equipped_relics()

    def validate_slots(self, slots: list[RelicSlot]) -> ValidationReport:
        return ValidationReport([self.checker.validate(slot) for slot in slots if slot.enabled])

    def write_slots(self, slots: list[RelicSlot], force: bool = False) -> ValidationReport:
        enabled_slots = [slot for slot in slots if slot.enabled]
        report = self.validate_slots(enabled_slots)
        if report.is_legal or force:
            self.memory.write_equipped_relics(enabled_slots)
        return report
