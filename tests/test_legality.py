from nightreign_relic_assistant.domain import EffectEntry, RelicSlot
from nightreign_relic_assistant.legality import LegalityChecker


def effect(
    effect_id,
    *,
    normal=False,
    deep=False,
    requires=False,
    debuff=False,
    compat=-1,
    order=100,
    name=None,
):
    return EffectEntry(
        id=effect_id,
        name=name or f"词条{effect_id}",
        explanation="",
        can_appear_normal=normal,
        can_appear_deep=deep,
        requires_debuff=requires,
        is_debuff=debuff,
        compatibility_id=compat,
        override_base_effect_id=order,
    )


def checker():
    entries = [
        effect(100, normal=True, deep=True, compat=10, order=100, name="通用A"),
        effect(101, normal=True, deep=True, compat=10, order=101, name="通用B"),
        effect(102, normal=True, deep=True, compat=-1, order=1, name="前置"),
        effect(200, normal=False, deep=True, requires=True, compat=20, order=1000, name="深夜需负面"),
        effect(201, normal=False, deep=True, requires=False, compat=21, order=1000, name="深夜无负面"),
        effect(300, debuff=True, name="负面A"),
        effect(301, debuff=True, name="负面B"),
        effect(400, normal=True, deep=False, name="普通限定"),
    ]
    return LegalityChecker({entry.id: entry for entry in entries})


def test_validation_order_starts_with_appear_then_conflict_then_order():
    slot = RelicSlot(
        slot_index=0,
        positives=[200, 101, 100],
        negatives=[-1, -1, -1],
    )

    result = checker().validate(slot)

    assert [issue.code for issue in result.issues[:3]] == [
        "cannot_appear",
        "effect_conflict",
        "invalid_order",
    ]
    assert "深夜需负面" in result.issues[0].message
    assert all(name in result.issues[1].message for name in ("通用A", "通用B"))
    assert result.issues[2].suggested_positive_order == [100, 101, 200]


def test_deep_required_debuff_is_position_bound_and_extra_negative_is_illegal():
    missing = RelicSlot(slot_index=3, positives=[200, -1, -1], negatives=[-1, -1, -1])
    extra = RelicSlot(slot_index=3, positives=[201, -1, -1], negatives=[300, -1, -1])

    missing_result = checker().validate(missing)
    extra_result = checker().validate(extra)

    assert missing_result.has_issue("missing_debuff")
    assert "第1个正面" in missing_result.issue("missing_debuff").message
    assert extra_result.has_issue("unexpected_debuff")
    assert "不需要负面" in extra_result.issue("unexpected_debuff").message


def test_deep_negative_must_be_debuff_and_negative_ids_cannot_repeat():
    slot = RelicSlot(slot_index=3, positives=[200, 200, -1], negatives=[300, 300, -1])

    result = checker().validate(slot)

    assert result.has_issue("duplicate_negative")
    assert "负面A" in result.issue("duplicate_negative").message


def test_disabled_slot_is_skipped():
    slot = RelicSlot(slot_index=0, enabled=False, positives=[200, 101, 100], negatives=[300, 300, -1])

    result = checker().validate(slot)

    assert result.is_legal
    assert result.issues == []
