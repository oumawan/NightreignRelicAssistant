from __future__ import annotations

from collections import Counter, defaultdict

from .domain import EMPTY_EFFECT, EffectEntry, LegalityIssue, LegalityResult, RelicSlot, active_effects


class LegalityChecker:
    def __init__(self, effects: dict[int, EffectEntry]) -> None:
        self.effects = effects

    def validate(self, slot: RelicSlot) -> LegalityResult:
        if not slot.enabled:
            return LegalityResult(slot=slot.copy(), issues=[])

        positives = self._slot_values(slot.positives)
        negatives = self._slot_values(slot.negatives)

        issues = self._check_can_appear(slot, positives, negatives)
        if issues:
            return LegalityResult(slot=slot.copy(), issues=issues)

        issues = self._check_conflicts(positives)
        if issues:
            return LegalityResult(slot=slot.copy(), issues=issues)

        order_issue = self._check_order(positives)
        if order_issue is not None:
            return LegalityResult(slot=slot.copy(), issues=[order_issue])

        issues = self._check_debuff_positions(slot, positives, negatives)
        if issues:
            return LegalityResult(slot=slot.copy(), issues=issues)

        duplicate_issue = self._check_duplicate_negatives(negatives)
        if duplicate_issue is not None:
            return LegalityResult(slot=slot.copy(), issues=[duplicate_issue])

        return LegalityResult(slot=slot.copy(), issues=[])

    def _slot_values(self, values: list[int]) -> list[tuple[int, int, EffectEntry | None]]:
        padded = (list(values) + [EMPTY_EFFECT, EMPTY_EFFECT, EMPTY_EFFECT])[:3]
        return [(idx, effect_id, self.effects.get(effect_id)) for idx, effect_id in enumerate(padded)]

    def _check_can_appear(
        self,
        slot: RelicSlot,
        positives: list[tuple[int, int, EffectEntry | None]],
        negatives: list[tuple[int, int, EffectEntry | None]],
    ) -> list[LegalityIssue]:
        bad: list[tuple[int, str]] = []

        for _, effect_id, entry in positives:
            if effect_id <= 0:
                continue
            if entry is None:
                bad.append((effect_id, f"{effect_id}（数据表中不存在）"))
                continue
            if entry.is_debuff:
                bad.append((effect_id, f"{entry.display}：负面词条不能放在正面槽"))
            elif slot.is_deep and not entry.can_appear_deep:
                bad.append((effect_id, f"{entry.display}：不能出现在深夜遗物"))
            elif not slot.is_deep and not entry.can_appear_normal:
                bad.append((effect_id, f"{entry.display}：不能出现在普通遗物"))

        for _, effect_id, entry in negatives:
            if effect_id <= 0:
                continue
            if not slot.is_deep:
                label = self._label(effect_id, entry)
                bad.append((effect_id, f"{label}：普通遗物不能出现负面槽词条"))
            elif entry is None:
                bad.append((effect_id, f"{effect_id}（数据表中不存在）"))
            elif not entry.is_debuff:
                bad.append((effect_id, f"{entry.display}：负面槽只能选择负面词条"))

        if not bad:
            return []
        return [
            LegalityIssue(
                code="cannot_appear",
                message="不可能出现词条：" + "；".join(text for _, text in bad),
                effect_ids=tuple(effect_id for effect_id, _ in bad),
            )
        ]

    def _check_conflicts(self, positives: list[tuple[int, int, EffectEntry | None]]) -> list[LegalityIssue]:
        grouped: dict[int, list[EffectEntry]] = defaultdict(list)
        for _, effect_id, entry in positives:
            if effect_id <= 0 or entry is None or entry.compatibility_id == -1:
                continue
            grouped[entry.compatibility_id].append(entry)

        issues: list[LegalityIssue] = []
        for entries in grouped.values():
            if len(entries) < 2:
                continue
            message = "词条冲突：" + "、".join(entry.display for entry in entries)
            issues.append(
                LegalityIssue(
                    code="effect_conflict",
                    message=message,
                    effect_ids=tuple(entry.id for entry in entries),
                )
            )
        return issues

    def _check_order(self, positives: list[tuple[int, int, EffectEntry | None]]) -> LegalityIssue | None:
        active = [(effect_id, entry) for _, effect_id, entry in positives if effect_id > 0]
        if len(active) < 2:
            return None

        sorted_ids = [
            effect_id
            for effect_id, _ in sorted(
                active,
                key=lambda item: (
                    item[1].override_base_effect_id if item[1] is not None else 10**9,
                    item[0],
                ),
            )
        ]
        current_ids = [effect_id for effect_id, _ in active]
        if current_ids == sorted_ids:
            return None

        return LegalityIssue(
            code="invalid_order",
            message=f"顺序不合法：当前顺序 {current_ids}，合法顺序 {sorted_ids}",
            effect_ids=tuple(current_ids),
            suggested_positive_order=sorted_ids,
        )

    def _check_debuff_positions(
        self,
        slot: RelicSlot,
        positives: list[tuple[int, int, EffectEntry | None]],
        negatives: list[tuple[int, int, EffectEntry | None]],
    ) -> list[LegalityIssue]:
        if not slot.is_deep:
            return []

        issues: list[LegalityIssue] = []
        for idx in range(3):
            _, positive_id, positive = positives[idx]
            _, negative_id, negative = negatives[idx]
            negative_active = negative_id > 0
            negative_is_valid_debuff = negative_active and negative is not None and negative.is_debuff

            if positive is not None and positive.requires_debuff:
                if not negative_active:
                    issues.append(
                        LegalityIssue(
                            code="missing_debuff",
                            message=f"缺少负面词条：第{idx + 1}个正面 {positive.display} 需要同位置负面",
                            effect_ids=(positive_id,),
                        )
                    )
            elif negative_is_valid_debuff:
                issues.append(
                    LegalityIssue(
                        code="unexpected_debuff",
                        message=f"负面是否存在：第{idx + 1}个正面不需要负面，但填入了 {negative.display}",
                        effect_ids=(negative_id,),
                    )
                )
        return issues

    def _check_duplicate_negatives(
        self,
        negatives: list[tuple[int, int, EffectEntry | None]],
    ) -> LegalityIssue | None:
        ids = [effect_id for _, effect_id, _ in negatives if effect_id > 0]
        duplicate_ids = sorted(effect_id for effect_id, count in Counter(ids).items() if count > 1)
        if not duplicate_ids:
            return None
        labels = [self._label(effect_id, self.effects.get(effect_id)) for effect_id in duplicate_ids]
        return LegalityIssue(
            code="duplicate_negative",
            message="负面词条重复：" + "、".join(labels),
            effect_ids=tuple(duplicate_ids),
        )

    @staticmethod
    def _label(effect_id: int, entry: EffectEntry | None) -> str:
        return entry.display if entry is not None else str(effect_id)
