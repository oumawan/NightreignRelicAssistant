from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..app_service import RelicAssistantService
from ..data import EffectRepository, SearchResult, SearchTag
from ..domain import EMPTY_EFFECT, EffectEntry, LegalityResult, RelicSlot, SymbolStatus
from ..legality import LegalityChecker
from ..memory import EacDetectedError, GameProcessNotFoundError, MemoryAssistant, RelicBackendUnavailableError
from ..resources import bundled_csv_path


APP_TITLE = "黑夜君临遗物修改助手"


class TagBadge(QLabel):
    COLORS = {
        "normal": ("#ffffff", "#2f3640", "#c8ced8"),
        "deep": ("#6d46d8", "#ffffff", "#6d46d8"),
        "requires_debuff": ("#d92d20", "#ffffff", "#d92d20"),
        "debuff": ("#b42318", "#ffffff", "#b42318"),
    }

    def __init__(self, tag: SearchTag) -> None:
        super().__init__(tag.label)
        bg, fg, border = self.COLORS.get(tag.kind, ("#eef2f6", "#344054", "#d0d5dd"))
        self.setObjectName(f"tag-{tag.kind}")
        self.setStyleSheet(
            f"background: {bg}; color: {fg}; border: 1px solid {border}; "
            "border-radius: 4px; padding: 1px 5px; font-size: 11px;"
        )


class SearchResultRow(QWidget):
    def __init__(self, result: SearchResult) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(6)
        label = QLabel(f"{result.entry.id} - {result.entry.name}")
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(label, stretch=1)
        for tag in result.tags:
            layout.addWidget(TagBadge(tag))


class EffectSearchDialog(QDialog):
    def __init__(self, repository: EffectRepository, initial_query: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        self.selected_entry: EffectEntry | None = None
        self.query_input = QLineEdit(initial_query)
        self.results_list = QListWidget()
        self._build_ui()
        self.refresh_results()

    def _build_ui(self) -> None:
        self.setWindowTitle("搜索词条")
        self.resize(720, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.query_input.setPlaceholderText("输入 ID 或关键词")
        self.query_input.textChanged.connect(self.refresh_results)
        self.results_list.itemDoubleClicked.connect(lambda _: self.accept_current())

        actions = QHBoxLayout()
        choose = QPushButton("选择")
        cancel = QPushButton("取消")
        choose.clicked.connect(self.accept_current)
        cancel.clicked.connect(self.reject)
        actions.addStretch()
        actions.addWidget(choose)
        actions.addWidget(cancel)

        layout.addWidget(self.query_input)
        layout.addWidget(self.results_list, stretch=1)
        layout.addLayout(actions)

    def refresh_results(self) -> None:
        self.results_list.clear()
        for result in self.repository.search(self.query_input.text()):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, result.entry.id)
            item.setSizeHint(SearchResultRow(result).sizeHint())
            self.results_list.addItem(item)
            self.results_list.setItemWidget(item, SearchResultRow(result))
        if self.results_list.count():
            self.results_list.setCurrentRow(0)

    def accept_current(self) -> None:
        item = self.results_list.currentItem()
        if item is None:
            return
        self.selected_entry = self.repository.get(int(item.data(Qt.ItemDataRole.UserRole)))
        self.accept()


class EffectEditorRow(QWidget):
    def __init__(self, repository: EffectRepository, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        self.selected_effect_id: int = EMPTY_EFFECT
        self.editor = QLineEdit()
        self.search_button = QPushButton("搜索")
        self.help_label = QLabel("?")
        self._build_ui(title)
        self.set_effect(None)

    def _build_ui(self, title: str) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title_label = QLabel(title)
        title_label.setFixedWidth(42)
        self.editor.setPlaceholderText("-1")
        self.search_button.setFixedWidth(52)
        self.help_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.help_label.setFixedWidth(20)
        self.help_label.setFont(QFont("Microsoft YaHei UI", 9, QFont.Weight.DemiBold))
        self.search_button.clicked.connect(self.open_search)
        self.editor.returnPressed.connect(self.resolve_text)

        layout.addWidget(title_label)
        layout.addWidget(self.editor, stretch=1)
        layout.addWidget(self.search_button)
        layout.addWidget(self.help_label)

    def open_search(self) -> None:
        dialog = EffectSearchDialog(self.repository, self.editor.text(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_entry is not None:
            self.set_effect(dialog.selected_entry)

    def resolve_text(self) -> None:
        effect_id = self.effect_id()
        if effect_id > 0 and effect_id in self.repository.effects:
            self.set_effect(self.repository.get(effect_id))

    def set_effect(self, entry: EffectEntry | None) -> None:
        if entry is None:
            self.selected_effect_id = EMPTY_EFFECT
            self.editor.setText("")
            self.help_label.setToolTip("")
            self.help_label.setObjectName("help-muted")
            self.help_label.setStyleSheet("color: #98a2b3;")
            return

        self.selected_effect_id = entry.id
        self.editor.setText(entry.display)
        if entry.explanation.strip():
            self.help_label.setToolTip(entry.explanation)
            self.help_label.setObjectName("help-active")
            self.help_label.setStyleSheet("color: #344054;")
        else:
            self.help_label.setToolTip("")
            self.help_label.setObjectName("help-muted")
            self.help_label.setStyleSheet("color: #98a2b3;")

    def set_slot_enabled(self, enabled: bool) -> None:
        self.editor.setEnabled(enabled)
        self.search_button.setEnabled(enabled)

    def effect_id(self) -> int:
        text = self.editor.text().strip()
        if not text:
            return EMPTY_EFFECT
        first = text.split(" - ", 1)[0].strip()
        try:
            return int(first)
        except ValueError:
            return self.selected_effect_id


class RelicPanel(QFrame):
    def __init__(self, slot_index: int, repository: EffectRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.slot_index = slot_index
        self.repository = repository
        self.enabled_checkbox = None
        self.positive_rows: list[EffectEditorRow] = []
        self.negative_rows: list[EffectEditorRow] = []
        self.effect_editors: list[QLineEdit] = []
        self.status_label = QLabel("未检查")
        self._build_ui()

    @property
    def type_label(self) -> str:
        return "深夜" if self.slot_index >= 3 else "普通"

    def _build_ui(self) -> None:
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setObjectName("relic-panel")
        self.setStyleSheet(
            "QFrame#relic-panel { border: 1px solid #d0d5dd; border-radius: 6px; background: #ffffff; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(7)

        header = QHBoxLayout()
        self.enabled_checkbox = QPushButton("启用")
        self.enabled_checkbox.setCheckable(True)
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.toggled.connect(self.set_panel_enabled)
        title = QLabel(f"遗物{self.slot_index + 1} · {self.type_label}")
        title.setFont(QFont("Microsoft YaHei UI", 10, QFont.Weight.DemiBold))
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.enabled_checkbox)
        layout.addLayout(header)

        layout.addWidget(QLabel("正面词条"))
        for idx in range(3):
            row = EffectEditorRow(self.repository, f"正{idx + 1}")
            self.positive_rows.append(row)
            self.effect_editors.append(row.editor)
            layout.addWidget(row)

        layout.addWidget(QLabel("负面词条"))
        for idx in range(3):
            row = EffectEditorRow(self.repository, f"负{idx + 1}")
            self.negative_rows.append(row)
            self.effect_editors.append(row.editor)
            layout.addWidget(row)

        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #667085;")
        layout.addWidget(self.status_label)

    def set_panel_enabled(self, enabled: bool) -> None:
        self.enabled_checkbox.setText("启用" if enabled else "关闭")
        for row in self.positive_rows + self.negative_rows:
            row.set_slot_enabled(enabled)
        self.status_label.setText("未检查" if enabled else "已关闭，跳过检查和写入")
        self.status_label.setStyleSheet("color: #667085;")

    def set_relic(self, slot: RelicSlot) -> None:
        self.enabled_checkbox.setChecked(slot.enabled)
        for row, effect_id in zip(self.positive_rows, (slot.positives + [EMPTY_EFFECT] * 3)[:3]):
            row.set_effect(self.repository.maybe_get(effect_id) if effect_id > 0 else None)
            if effect_id > 0 and effect_id not in self.repository.effects:
                row.editor.setText(str(effect_id))
        for row, effect_id in zip(self.negative_rows, (slot.negatives + [EMPTY_EFFECT] * 3)[:3]):
            row.set_effect(self.repository.maybe_get(effect_id) if effect_id > 0 else None)
            if effect_id > 0 and effect_id not in self.repository.effects:
                row.editor.setText(str(effect_id))

    def to_relic(self) -> RelicSlot:
        return RelicSlot(
            slot_index=self.slot_index,
            enabled=self.enabled_checkbox.isChecked(),
            positives=[row.effect_id() for row in self.positive_rows],
            negatives=[row.effect_id() for row in self.negative_rows],
        )

    def set_result(self, result: LegalityResult) -> None:
        if not result.slot.enabled:
            self.status_label.setText("已关闭，跳过检查和写入")
            self.status_label.setStyleSheet("color: #667085;")
        elif result.is_legal:
            self.status_label.setText("合法")
            self.status_label.setStyleSheet("color: #067647;")
        else:
            self.status_label.setText("\n".join(issue.message for issue in result.issues))
            self.status_label.setStyleSheet("color: #b42318;")


class MainWindow(QMainWindow):
    def __init__(
        self,
        repository: EffectRepository | None = None,
        service: RelicAssistantService | None = None,
    ) -> None:
        super().__init__()
        self.repository = repository or EffectRepository.from_csv(bundled_csv_path())
        self.service = service or RelicAssistantService(
            memory=MemoryAssistant(),
            checker=LegalityChecker(self.repository.effects),
        )
        self.relic_panels: list[RelicPanel] = []
        self.status_label = QLabel("未连接")
        self.symbol_status_label = QLabel("符号未扫描")
        self._build_ui()

    def _build_ui(self) -> None:
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 820)
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(10)
        self.setCentralWidget(root)

        root_layout.addLayout(self._build_toolbar())
        root_layout.addWidget(self._build_relic_area(), stretch=1)

    def _build_toolbar(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        connect = QPushButton("连接当前游戏")
        read = QPushButton("读取当前配装")
        check = QPushButton("检验合法性")
        write = QPushButton("一键修改")
        scan = QPushButton("重新扫描符号")
        connect.clicked.connect(self.connect_game)
        read.clicked.connect(self.read_relics)
        check.clicked.connect(self.validate_relics)
        write.clicked.connect(self.write_relics)
        scan.clicked.connect(self.scan_symbols)
        self.status_label.setMinimumWidth(180)
        self.symbol_status_label.setMinimumWidth(420)
        self.symbol_status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(connect)
        layout.addWidget(read)
        layout.addWidget(check)
        layout.addWidget(write)
        layout.addWidget(scan)
        layout.addStretch()
        layout.addWidget(self.status_label)
        layout.addWidget(self.symbol_status_label)
        return layout

    def _build_relic_area(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setSpacing(12)
        for index in range(6):
            panel = RelicPanel(index, self.repository)
            self.relic_panels.append(panel)
            grid.addWidget(panel, index // 2, index % 2)
        scroll.setWidget(container)
        return scroll

    def collect_slots(self) -> list[RelicSlot]:
        return [panel.to_relic() for panel in self.relic_panels]

    def connect_game(self) -> None:
        try:
            result, symbol_status = self.service.connect_game()
            self.status_label.setText(f"已连接 PID {result.pid}")
            self.set_symbol_status(symbol_status)
        except EacDetectedError as exc:
            self.show_error("无法连接", str(exc))
        except GameProcessNotFoundError as exc:
            self.show_error("未找到游戏", str(exc))
        except Exception as exc:
            self.show_error("连接失败", str(exc))

    def scan_symbols(self) -> None:
        try:
            self.set_symbol_status(self.service.scan_symbols())
        except Exception as exc:
            self.show_error("符号扫描失败", str(exc))

    def set_symbol_status(self, status: SymbolStatus) -> None:
        parts: list[str] = []
        for name in ("GameDataMan", "CSGaitem"):
            value = status.symbols.get(name)
            parts.append(f"{name}: 0x{value:X}" if value is not None else f"{name}: 未找到")
        self.symbol_status_label.setText(" | ".join(parts))
        self.symbol_status_label.setToolTip(status.message)
        if not status.connected or any(value is None for value in status.symbols.values()):
            self.symbol_status_label.setStyleSheet("color: #9a6700;")
        else:
            self.symbol_status_label.setStyleSheet("color: #067647;")

    def read_relics(self) -> None:
        try:
            slots = self.service.read_relics()
            for panel, slot in zip(self.relic_panels, slots):
                panel.set_relic(slot)
            self.status_label.setText("已读取 6 个遗物")
        except RelicBackendUnavailableError as exc:
            self.show_error("读取失败", str(exc))
        except Exception as exc:
            self.show_error("读取失败", str(exc))

    def validate_relics(self):
        report = self.service.validate_slots(self.collect_slots())
        result_by_slot = {result.slot.slot_index: result for result in report.results}
        for panel in self.relic_panels:
            result = result_by_slot.get(panel.slot_index)
            if result is not None:
                panel.set_result(result)
            elif not panel.enabled_checkbox.isChecked():
                panel.set_result(LegalityResult(slot=panel.to_relic(), issues=[]))
        if report.is_legal:
            self.status_label.setText("启用遗物均合法")
        else:
            self.status_label.setText("存在不合法遗物")
        return report

    def write_relics(self) -> None:
        slots = self.collect_slots()
        report = self.service.validate_slots(slots)
        if not report.is_legal:
            message = "\n".join(report.format_messages())
            answer = QMessageBox.warning(
                self,
                "发现不合法遗物",
                f"{message}\n\n是否强制写入启用的遗物？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.validate_relics()
                return
        try:
            final_report = self.service.write_slots(slots, force=not report.is_legal)
            for result in final_report.results:
                self.relic_panels[result.slot.slot_index].set_result(result)
            self.status_label.setText("已写入启用遗物")
        except RelicBackendUnavailableError as exc:
            self.show_error("写入失败", str(exc))
        except Exception as exc:
            self.show_error("写入失败", str(exc))

    def show_error(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)


def main() -> None:
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
