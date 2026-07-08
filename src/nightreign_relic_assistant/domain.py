from __future__ import annotations

from dataclasses import dataclass, field, replace


EMPTY_EFFECT = -1


@dataclass(frozen=True, slots=True)
class EffectEntry:
    id: int
    name: str
    explanation: str
    can_appear_normal: bool
    can_appear_deep: bool
    requires_debuff: bool
    is_debuff: bool
    compatibility_id: int
    override_base_effect_id: int

    @property
    def display(self) -> str:
        return f"{self.id} - {self.name}" if self.name else str(self.id)


@dataclass(slots=True)
class RelicSlot:
    slot_index: int
    enabled: bool = True
    positives: list[int] = field(default_factory=lambda: [EMPTY_EFFECT] * 3)
    negatives: list[int] = field(default_factory=lambda: [EMPTY_EFFECT] * 3)

    @property
    def is_deep(self) -> bool:
        return self.slot_index >= 3

    @property
    def type_label(self) -> str:
        return "深夜" if self.is_deep else "普通"

    def copy(self) -> "RelicSlot":
        return replace(self, positives=list(self.positives), negatives=list(self.negatives))

    def normalized(self) -> "RelicSlot":
        copy = self.copy()
        copy.positives = normalize_effect_slots(copy.positives)
        copy.negatives = normalize_effect_slots(copy.negatives)
        return copy


@dataclass(frozen=True, slots=True)
class LegalityIssue:
    code: str
    message: str
    severity: str = "error"
    effect_ids: tuple[int, ...] = ()
    suggested_positive_order: list[int] | None = None


@dataclass(slots=True)
class LegalityResult:
    slot: RelicSlot
    issues: list[LegalityIssue] = field(default_factory=list)

    @property
    def is_legal(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    def has_issue(self, code: str) -> bool:
        return any(issue.code == code for issue in self.issues)

    def issue(self, code: str) -> LegalityIssue:
        for issue in self.issues:
            if issue.code == code:
                return issue
        raise KeyError(code)


@dataclass(slots=True)
class ValidationReport:
    results: list[LegalityResult]

    @property
    def is_legal(self) -> bool:
        return all(result.is_legal for result in self.results)

    @property
    def issues(self) -> list[LegalityIssue]:
        return [issue for result in self.results for issue in result.issues]

    def format_messages(self) -> list[str]:
        messages: list[str] = []
        for result in self.results:
            if not result.issues:
                continue
            header = f"遗物{result.slot.slot_index + 1}（{result.slot.type_label}）"
            for issue in result.issues:
                messages.append(f"{header}: {issue.message}")
        return messages


@dataclass(frozen=True, slots=True)
class ConnectionResult:
    pid: int
    process_name: str
    message: str = ""


@dataclass(frozen=True, slots=True)
class SymbolStatus:
    connected: bool
    symbols: dict[str, int | None]
    message: str = ""


def active_effects(effect_ids: list[int]) -> list[int]:
    return [effect_id for effect_id in effect_ids if effect_id > 0]


def normalize_effect_slots(effect_ids: list[int], size: int = 3) -> list[int]:
    active = active_effects(effect_ids)
    return (active + [EMPTY_EFFECT] * size)[:size]


def positioned_effect_slots(effect_ids: list[int], size: int = 3) -> list[int]:
    return (list(effect_ids) + [EMPTY_EFFECT] * size)[:size]
