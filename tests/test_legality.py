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
        name=name or f"effect-{effect_id}",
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
        effect(100, normal=True, deep=True, compat=10, order=100, name="shared-a"),
        effect(101, normal=True, deep=True, compat=10, order=101, name="shared-b"),
        effect(102, normal=True, deep=True, compat=-1, order=1, name="early"),
        effect(200, normal=False, deep=True, requires=True, compat=20, order=1000, name="deep-requires-debuff"),
        effect(201, normal=False, deep=True, requires=False, compat=21, order=1000, name="deep-no-debuff"),
        effect(202, normal=False, deep=True, requires=True, compat=22, order=1001, name="deep-requires-debuff-b"),
        effect(300, debuff=True, name="debuff-a"),
        effect(301, debuff=True, name="debuff-b"),
        effect(400, normal=True, deep=False, name="normal-only"),
    ]
    return LegalityChecker({entry.id: entry for entry in entries})


def issue_codes(result):
    return [issue.code for issue in result.issues]


def test_validation_stops_after_cannot_appear_before_later_checks():
    slot = RelicSlot(slot_index=0, positives=[200, 101, 100], negatives=[-1, -1, -1])

    result = checker().validate(slot)

    assert issue_codes(result) == ["cannot_appear"]
    assert "deep-requires-debuff" in result.issues[0].message


def test_validation_stops_after_conflict_before_order():
    slot = RelicSlot(slot_index=0, positives=[101, 100, 102], negatives=[-1, -1, -1])

    result = checker().validate(slot)

    assert issue_codes(result) == ["effect_conflict"]
    assert all(name in result.issues[0].message for name in ("shared-a", "shared-b"))


def test_validation_stops_after_order_before_debuff_checks():
    slot = RelicSlot(slot_index=3, positives=[200, 102, -1], negatives=[-1, -1, -1])

    result = checker().validate(slot)

    assert issue_codes(result) == ["invalid_order"]
    assert result.issues[0].suggested_positive_order == [102, 200]


def test_validation_stops_after_debuff_position_before_duplicate_negative():
    slot = RelicSlot(slot_index=3, positives=[200, -1, -1], negatives=[300, 300, -1])

    result = checker().validate(slot)

    assert issue_codes(result) == ["unexpected_debuff"]


def test_deep_required_debuff_is_position_bound_and_extra_negative_is_illegal():
    missing = RelicSlot(slot_index=3, positives=[200, -1, -1], negatives=[-1, -1, -1])
    extra = RelicSlot(slot_index=3, positives=[201, -1, -1], negatives=[300, -1, -1])

    missing_result = checker().validate(missing)
    extra_result = checker().validate(extra)

    assert missing_result.has_issue("missing_debuff")
    assert extra_result.has_issue("unexpected_debuff")


def test_reaching_duplicate_step_detects_repeated_negative_ids():
    slot = RelicSlot(slot_index=3, positives=[200, 202, -1], negatives=[300, 300, -1])

    result = checker().validate(slot)

    assert issue_codes(result) == ["duplicate_negative"]
    assert "debuff-a" in result.issues[0].message


def test_disabled_slot_is_skipped():
    slot = RelicSlot(slot_index=0, enabled=False, positives=[200, 101, 100], negatives=[300, 300, -1])

    result = checker().validate(slot)

    assert result.is_legal
    assert result.issues == []
