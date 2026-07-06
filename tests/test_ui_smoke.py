import os
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QComboBox

from nightreign_relic_assistant.data import EffectRepository
from nightreign_relic_assistant.ui.main_window import TAGS_ROLE, MainWindow


SOURCE_CSV = Path(r"D:\Code\testCodwe\relic_effect_legality_table_zh-CN.csv")


def test_main_window_starts_with_six_relic_panels_and_disabled_panel_locks_inputs():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)

    window = MainWindow(repository=repo)
    panel = window.relic_panels[0]
    panel.enabled_checkbox.setChecked(False)

    assert len(window.relic_panels) == 6
    assert all(not editor.isEnabled() for editor in panel.effect_editors)

    window.close()
    app.processEvents()


def test_relic_panels_are_grouped_left_normal_and_right_deep():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)

    window = MainWindow(repository=repo)

    assert window.panel_grid_positions == {
        0: (1, 0),
        1: (2, 0),
        2: (3, 0),
        3: (1, 1),
        4: (2, 1),
        5: (3, 1),
    }
    assert [panel.type_label for panel in window.relic_panels[:3]] == ["普通", "普通", "普通"]
    assert [panel.type_label for panel in window.relic_panels[3:]] == ["深夜", "深夜", "深夜"]

    window.close()
    app.processEvents()


def test_effect_slot_uses_editable_dropdown_with_filterable_tagged_items():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)
    window = MainWindow(repository=repo)
    row = window.relic_panels[3].positive_rows[0]

    assert isinstance(row.combo, QComboBox)
    assert row.combo.isEditable()

    row.combo.lineEdit().setText("6001400")
    row.combo.lineEdit().textEdited.emit("6001400")
    app.processEvents()

    assert row.combo.count() >= 1
    assert row.combo.itemData(0) == 6001400
    assert row.combo.itemData(0, TAGS_ROLE) == ["深夜", "需负面"]

    window.close()
    app.processEvents()


def test_typing_in_effect_dropdown_filters_and_opens_popup_immediately():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)
    window = MainWindow(repository=repo)
    row = window.relic_panels[3].positive_rows[0]

    row.combo.lineEdit().setText("6001400")
    row.combo.lineEdit().textEdited.emit("6001400")
    app.processEvents()

    assert row.combo.view().isVisible()
    assert 0 < row.combo.count() < len(repo.effects)
    assert row.combo.itemData(0) == 6001400

    row.combo.hidePopup()
    window.close()
    app.processEvents()


def test_selected_effect_dropdown_can_be_reopened_to_replace_without_manual_clear():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)
    window = MainWindow(repository=repo)
    row = window.relic_panels[3].positive_rows[0]

    row.set_effect(repo.get(6001400))
    row.combo.showPopup()
    app.processEvents()

    assert row.combo.count() == len(repo.effects)
    assert row.combo.view().isVisible()

    row.combo.hidePopup()
    window.close()
    app.processEvents()


def test_help_marker_updates_when_effect_is_committed_from_typed_search():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)
    window = MainWindow(repository=repo)
    row = window.relic_panels[3].positive_rows[0]

    row.combo.lineEdit().setText("6001400")
    row.combo.lineEdit().textEdited.emit("6001400")
    row.combo.lineEdit().editingFinished.emit()

    assert repo.get(6001400).explanation in row.help_label.toolTip()
    assert row.combo.toolTip() == row.help_label.toolTip()
    assert "help-active" in row.help_label.objectName()

    window.close()
    app.processEvents()


def test_help_marker_is_grey_without_explanation_and_tooltip_when_present():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)
    window = MainWindow(repository=repo)

    window.relic_panels[0].positive_rows[0].set_effect(repo.get(6001400))
    window.relic_panels[0].positive_rows[1].set_effect(repo.get(10000))

    assert "物理攻击力+10.5%" in window.relic_panels[0].positive_rows[0].help_label.toolTip()
    assert "help-muted" in window.relic_panels[0].positive_rows[1].help_label.objectName()

    window.close()
    app.processEvents()
