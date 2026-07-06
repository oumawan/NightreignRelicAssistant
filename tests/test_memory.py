from nightreign_relic_assistant.domain import RelicSlot
from nightreign_relic_assistant.memory import NativeRelicBackend


class FakePymem:
    def __init__(self):
        self.memory = bytearray(0x9000)

    def read_bytes(self, address, size):
        return bytes(self.memory[address : address + size])

    def write_bytes(self, address, data, size):
        self.memory[address : address + size] = data[:size]

    def write_ptr(self, address, value):
        self.write_bytes(address, value.to_bytes(8, "little", signed=False), 8)

    def write_i16(self, address, value):
        self.write_bytes(address, value.to_bytes(2, "little", signed=True), 2)

    def write_i32(self, address, value):
        self.write_bytes(address, value.to_bytes(4, "little", signed=True), 4)

    def read_i32(self, address):
        return int.from_bytes(self.read_bytes(address, 4), "little", signed=True)


def build_memory():
    pm = FakePymem()
    game_data_symbol = 0x1000
    csgaitem_symbol = 0x1010
    game_data = 0x2000
    current_data = 0x3000
    csgaitem = 0x4000
    item_indices = [2, 4, 6, 8, 10, 12]

    pm.write_ptr(game_data_symbol, game_data)
    pm.write_ptr(game_data + 0x8, current_data)
    pm.write_ptr(csgaitem_symbol, csgaitem)

    entries = []
    for slot_index, item_index in enumerate(item_indices):
        entry = 0x5000 + slot_index * 0x100
        entries.append(entry)
        pm.write_i16(current_data + 0x2F4 + slot_index * 4, item_index)
        pm.write_ptr(csgaitem + 0x8 + 0x8 * item_index, entry)
        pm.write_i32(entry + 0x18, 7000000 + slot_index)
        pm.write_i32(entry + 0x1C, 7000100 + slot_index)
        pm.write_i32(entry + 0x20, -1)
        pm.write_i32(entry + 0x40, 300000 + slot_index)
        pm.write_i32(entry + 0x44, -1)
        pm.write_i32(entry + 0x48, -1)

    backend = NativeRelicBackend(
        process_memory=pm,
        symbols={"GameDataMan": game_data_symbol, "CSGaitem": csgaitem_symbol},
    )
    return backend, pm, entries


def test_reads_six_equipped_relics_from_ct_pointer_chain():
    backend, _, _ = build_memory()

    slots = backend.read_equipped_relics()

    assert len(slots) == 6
    assert slots[0] == RelicSlot(slot_index=0, positives=[7000000, 7000100, -1], negatives=[300000, -1, -1])
    assert slots[5] == RelicSlot(slot_index=5, positives=[7000005, 7000105, -1], negatives=[300005, -1, -1])


def test_writes_positive_and_negative_offsets_and_clears_missing_values():
    backend, pm, entries = build_memory()

    backend.write_equipped_relics([RelicSlot(slot_index=0, positives=[7000200], negatives=[])])

    entry = entries[0]
    assert [pm.read_i32(entry + offset) for offset in (0x18, 0x1C, 0x20)] == [7000200, -1, -1]
    assert [pm.read_i32(entry + offset) for offset in (0x40, 0x44, 0x48)] == [-1, -1, -1]
