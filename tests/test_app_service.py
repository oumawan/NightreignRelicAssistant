from nightreign_relic_assistant.app_service import RelicAssistantService
from nightreign_relic_assistant.domain import EffectEntry, RelicSlot
from nightreign_relic_assistant.legality import LegalityChecker


class FakeMemory:
    def __init__(self):
        self.written = None

    def write_equipped_relics(self, slots):
        self.written = slots


def entry(effect_id, *, normal=True):
    return EffectEntry(
        id=effect_id,
        name=f"词条{effect_id}",
        explanation="",
        can_appear_normal=normal,
        can_appear_deep=True,
        requires_debuff=False,
        is_debuff=False,
        compatibility_id=-1,
        override_base_effect_id=effect_id,
    )


def test_service_writes_only_enabled_slots_after_validation():
    memory = FakeMemory()
    checker = LegalityChecker({100: entry(100), 200: entry(200)})
    service = RelicAssistantService(memory=memory, checker=checker)
    slots = [
        RelicSlot(slot_index=0, enabled=True, positives=[100, -1, -1]),
        RelicSlot(slot_index=1, enabled=False, positives=[200, -1, -1]),
    ]

    report = service.write_slots(slots)

    assert report.is_legal
    assert [slot.slot_index for slot in memory.written] == [0]


def test_service_blocks_illegal_slots_unless_forced():
    memory = FakeMemory()
    checker = LegalityChecker({200: entry(200, normal=False)})
    service = RelicAssistantService(memory=memory, checker=checker)
    slots = [RelicSlot(slot_index=0, enabled=True, positives=[200, -1, -1])]

    report = service.write_slots(slots)
    forced_report = service.write_slots(slots, force=True)

    assert not report.is_legal
    assert memory.written is not None
    assert not forced_report.is_legal
