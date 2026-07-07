import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit, QListWidget

from nightreign_relic_assistant.data import EffectRepository
from nightreign_relic_assistant.domain import EMPTY_EFFECT
from nightreign_relic_assistant.ui.main_window import TAGS_ROLE, MainWindow


SOURCE_CSV = Path(r"D:\Code\testCodwe\relic_effect_legality_table_zh-CN.csv")


def make_window():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    repo = EffectRepository.from_csv(SOURCE_CSV)
    window = MainWindow(repository=repo)
    window.show()
    app.processEvents()
    return app, repo, window


def close_window(app, window):
    for panel in window.relic_panels:
        for row in panel.positive_rows + panel.negative_rows:
            row.selector.hidePopup()
    window.close()
    app.processEvents()


def test_main_window_starts_with_six_relic_panels_and_disabled_panel_locks_inputs():
    app, _, window = make_window()
    panel = window.relic_panels[0]
    panel.enabled_checkbox.setChecked(False)

    assert len(window.relic_panels) == 6
    assert all(not editor.isEnabled() for editor in panel.effect_editors)

    close_window(app, window)


def test_relic_panels_are_grouped_left_normal_and_right_deep():
    app, _, window = make_window()

    assert window.panel_grid_positions == {
        0: (1, 0),
        1: (2, 0),
        2: (3, 0),
        3: (1, 1),
        4: (2, 1),
        5: (3, 1),
    }
    assert [panel.slot_index for panel in window.relic_panels[:3]] == [0, 1, 2]
    assert [panel.slot_index for panel in window.relic_panels[3:]] == [3, 4, 5]

    close_window(app, window)


def test_effect_slot_uses_independent_input_and_filter_list_with_tagged_items():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    assert isinstance(selector.input, QLineEdit)
    assert isinstance(selector.popup_list, QListWidget)

    selector.input.setText("6001400")
    selector.input.textEdited.emit("6001400")
    app.processEvents()

    expected_tags = repo.result_for(6001400).tag_labels
    assert selector.popup_list.count() >= 1
    assert selector.popup_list.item(0).data(Qt.ItemDataRole.UserRole) == 6001400
    assert selector.popup_list.item(0).data(TAGS_ROLE) == expected_tags
    assert selector.input.text() == "6001400"
    assert selector.selected_effect_id == EMPTY_EFFECT

    close_window(app, window)


def test_typing_filters_popup_while_input_keeps_normal_editing_keys():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    selector.input.setFocus()
    QTest.keyClicks(selector.input, "6001400")
    app.processEvents()

    assert selector.popup_list.isVisible()
    assert 0 < selector.popup_list.count() < len(repo.effects)
    assert selector.popup_list.item(0).data(Qt.ItemDataRole.UserRole) == 6001400

    QTest.keyClick(selector.input, Qt.Key.Key_Backspace)
    app.processEvents()

    assert selector.input.text() == "600140"
    assert selector.popup_list.item(0).data(Qt.ItemDataRole.UserRole) == 6001400

    selector.input.setCursorPosition(3)
    QTest.keyClick(selector.input, Qt.Key.Key_Delete)
    app.processEvents()

    assert selector.input.text() == "60040"

    close_window(app, window)


def test_clicking_filter_result_overwrites_input_and_commits_selection():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    selector.input.setText("6001400")
    selector.input.textEdited.emit("6001400")
    app.processEvents()

    item = selector.popup_list.item(0)
    selector.popup_list.itemPressed.emit(item)
    app.processEvents()

    assert selector.input.text() == repo.get(6001400).display
    assert selector.selected_effect_id == 6001400
    assert row.effect_id() == 6001400
    assert not selector.popup_list.isVisible()

    close_window(app, window)


def test_pressing_filtered_character_result_commits_that_exact_item():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    selector.input.setText("[追踪者]")
    selector.input.textEdited.emit("[追踪者]")
    app.processEvents()

    target_id = 7032400
    target = next(
        selector.popup_list.item(index)
        for index in range(selector.popup_list.count())
        if selector.popup_list.item(index).data(Qt.ItemDataRole.UserRole) == target_id
    )
    selector.popup_list.itemPressed.emit(target)
    app.processEvents()

    assert selector.input.text() == repo.get(target_id).display
    assert selector.selected_effect_id == target_id
    assert row.effect_id() == target_id
    assert not selector.popup_list.isVisible()

    close_window(app, window)


def test_pressing_non_first_filtered_result_after_incremental_typing_commits_exact_item():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    selector.input.setFocus()
    for text in ["追", "追踪", "追踪者"]:
        selector.input.setText(text)
        selector.input.textEdited.emit(text)
        app.processEvents()

    assert selector.popup_list.count() > 1
    target = selector.popup_list.item(selector.popup_list.count() - 1)
    target_id = target.data(Qt.ItemDataRole.UserRole)
    assert target_id != selector.popup_list.item(0).data(Qt.ItemDataRole.UserRole)

    selector.popup_list.itemPressed.emit(target)
    app.processEvents()

    assert selector.input.text() == repo.get(target_id).display
    assert selector.selected_effect_id == target_id
    assert row.effect_id() == target_id
    assert not selector.popup_list.isVisible()

    close_window(app, window)


def test_selected_effect_popup_can_browse_all_and_replace_without_manual_clear():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    row.set_effect(repo.get(6001400))
    selector.showPopup()
    app.processEvents()

    assert selector.popup_list.count() == len(repo.effects)
    assert selector.popup_list.isVisible()

    replacement = next(
        selector.popup_list.item(index)
        for index in range(selector.popup_list.count())
        if selector.popup_list.item(index).data(Qt.ItemDataRole.UserRole) == 10000
    )
    selector.popup_list.itemPressed.emit(replacement)
    app.processEvents()

    assert selector.input.text() == repo.get(10000).display
    assert row.effect_id() == 10000

    close_window(app, window)


def test_help_marker_updates_when_effect_is_committed_from_filter_result():
    app, repo, window = make_window()
    row = window.relic_panels[3].positive_rows[0]
    selector = row.selector

    selector.input.setText("6001400")
    selector.input.textEdited.emit("6001400")
    selector.popup_list.itemPressed.emit(selector.popup_list.item(0))
    app.processEvents()

    assert repo.get(6001400).explanation in row.help_label.toolTip()
    assert selector.toolTip() == row.help_label.toolTip()
    assert "help-active" in row.help_label.objectName()

    close_window(app, window)


def test_help_marker_is_grey_without_explanation_and_tooltip_when_present():
    app, repo, window = make_window()

    window.relic_panels[0].positive_rows[0].set_effect(repo.get(6001400))
    window.relic_panels[0].positive_rows[1].set_effect(repo.get(10000))

    assert repo.get(6001400).explanation in window.relic_panels[0].positive_rows[0].help_label.toolTip()
    assert "help-muted" in window.relic_panels[0].positive_rows[1].help_label.objectName()

    close_window(app, window)
