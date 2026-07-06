from pathlib import Path

from nightreign_relic_assistant.data import EffectRepository, SearchTag


SOURCE_CSV = Path(r"D:\Code\testCodwe\relic_effect_legality_table_zh-CN.csv")


def test_repository_reads_current_chinese_csv_with_encoding_fallback():
    repo = EffectRepository.from_csv(SOURCE_CSV)

    assert len(repo.effects) == 1089
    assert len(set(repo.effects)) == 1089
    assert repo.get(6001400).name == "提升物理攻击力＋３"
    assert repo.get(6001400).requires_debuff


def test_search_matches_id_name_and_explanation_and_returns_stacked_tags():
    repo = EffectRepository.from_csv(SOURCE_CSV)

    by_id = repo.search("6001400")
    by_name = repo.search("物理攻击力＋３")
    by_explanation = repo.search("物理攻击力+10.5%")

    assert by_id[0].entry.id == 6001400
    assert by_name[0].entry.id == 6001400
    assert by_explanation[0].entry.id == 6001400
    assert SearchTag("深夜", "deep") in by_id[0].tags
    assert SearchTag("需负面", "requires_debuff") in by_id[0].tags


def test_tags_are_stacked_from_csv_flags():
    repo = EffectRepository.from_csv(SOURCE_CSV)

    normal_deep = repo.result_for(6630000)
    debuff = repo.result_for(320001)

    assert normal_deep.tag_labels == ["普通", "深夜"]
    assert debuff.tag_labels == ["负面"]
