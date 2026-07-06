from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .domain import EffectEntry


CSV_ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "cp936")


@dataclass(frozen=True, slots=True)
class SearchTag:
    label: str
    kind: str


@dataclass(frozen=True, slots=True)
class SearchResult:
    entry: EffectEntry
    tags: list[SearchTag]

    @property
    def tag_labels(self) -> list[str]:
        return [tag.label for tag in self.tags]


class EffectRepository:
    def __init__(self, effects: dict[int, EffectEntry]) -> None:
        self.effects = effects

    @classmethod
    def from_csv(cls, path: str | Path) -> "EffectRepository":
        rows = cls._read_csv_with_fallback(Path(path))
        effects: dict[int, EffectEntry] = {}
        for row in rows:
            effect_id = _int(row.get("ID"), None)
            if effect_id is None:
                continue
            effects[effect_id] = EffectEntry(
                id=effect_id,
                name=str(row.get("Name") or ""),
                explanation=str(row.get("explanation") or ""),
                can_appear_normal=_flag(row.get("canAppearNormal")),
                can_appear_deep=_flag(row.get("canAppearDeep")),
                requires_debuff=_flag(row.get("requiresDebuff")),
                is_debuff=_flag(row.get("isDebuff")),
                compatibility_id=_int(row.get("compatibilityId"), -1) or -1,
                override_base_effect_id=_int(row.get("overrideBaseEffectId"), -1) or -1,
            )
        return cls(effects)

    @staticmethod
    def _read_csv_with_fallback(path: Path) -> list[dict[str, str]]:
        errors: list[str] = []
        for encoding in CSV_ENCODINGS:
            try:
                with path.open("r", encoding=encoding, newline="") as handle:
                    return list(csv.DictReader(handle))
            except UnicodeDecodeError as exc:
                errors.append(f"{encoding}: {exc}")
            except OSError:
                raise
        raise UnicodeDecodeError("csv", b"", 0, 1, "; ".join(errors))

    def get(self, effect_id: int) -> EffectEntry:
        return self.effects[effect_id]

    def maybe_get(self, effect_id: int) -> EffectEntry | None:
        return self.effects.get(effect_id)

    def result_for(self, effect_id: int) -> SearchResult:
        entry = self.get(effect_id)
        return SearchResult(entry=entry, tags=self.tags_for(entry))

    def tags_for(self, entry: EffectEntry) -> list[SearchTag]:
        tags: list[SearchTag] = []
        if entry.can_appear_normal:
            tags.append(SearchTag("普通", "normal"))
        if entry.can_appear_deep:
            tags.append(SearchTag("深夜", "deep"))
        if entry.requires_debuff:
            tags.append(SearchTag("需负面", "requires_debuff"))
        if entry.is_debuff:
            tags.append(SearchTag("负面", "debuff"))
        return tags

    def search(self, query: str, limit: int = 80) -> list[SearchResult]:
        normalized = query.strip().lower()
        results: list[tuple[tuple[int, int], EffectEntry]] = []
        for entry in self.effects.values():
            if normalized and not self._matches(entry, normalized):
                continue
            priority = self._priority(entry, normalized)
            results.append((priority, entry))
        results.sort(key=lambda item: item[0])
        return [SearchResult(entry=entry, tags=self.tags_for(entry)) for _, entry in results[:limit]]

    @staticmethod
    def _matches(entry: EffectEntry, query: str) -> bool:
        haystack = f"{entry.id} {entry.name} {entry.explanation}".lower()
        return query in haystack

    @staticmethod
    def _priority(entry: EffectEntry, query: str) -> tuple[int, int]:
        if query and str(entry.id).startswith(query):
            return (0, entry.id)
        if query and query in str(entry.id):
            return (1, entry.id)
        return (2, entry.id)


def _flag(value: object) -> bool:
    return str(value or "").strip() == "1"


def _int(value: object, default: int | None) -> int | None:
    try:
        if value is None or value == "":
            return default
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default
