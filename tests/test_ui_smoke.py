import os
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from nightreign_relic_assistant.data import EffectRepository
from nightreign_relic_assistant.ui.main_window import MainWindow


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
