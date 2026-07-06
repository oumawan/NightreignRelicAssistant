from __future__ import annotations

import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from ..app_service import RelicAssistantService
from ..data import EffectRepository, SearchTag
from ..domain import EMPTY_EFFECT, EffectEntry, LegalityResult, RelicSlot, SymbolStatus
from ..legality import LegalityChecker
from ..memory import EacDetectedError, GameProcessNotFoundError, MemoryAssistant, RelicBackendUnavailableError
from ..resources import bundled_csv_path


APP_TITLE = "黑夜君临遗物修改助手"
TAGS_ROLE = int(Qt.ItemDataRole.UserRole) + 10


class EffectItemDelegate(QStyledItemDelegate):
    TAG_COLORS = {
        "普通": ("#ffffff", "#2f3640", "#c8ced8"),
        "深夜": ("#6d46d8", "#ffffff", "#6d46d8"),
        "需负面": ("#d92d20", "#ffffff", "#d92d20"),
        "负面": ("#b42318", "#ffffff", "#b42318"),
    }

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        self.initStyleOption(option, index)
        widget = option.widget
        if widget is not None:
            widget.style().drawPrimitive(widget.style().PrimitiveElement.PE_PanelItemViewItem, option, painter, widget)

        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        tags = index.data(TAGS_ROLE) or []
        rect = option.rect.adjusted(8, 0, -8, 0)
        painter.setPen(QColor("#1f2937"))
        text_rect = QRect(rect.left(), rect.top(), max(80, rect.width() - 210), rect.height())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

        x = text_rect.right() + 8
        for label in tags:
            bg, fg, border = self.TAG_COLORS.get(label, ("#eef2f6", "#344054", "#d0d5dd"))
            width = max(38, painter.fontMetrics().horizontalAdvance(label) + 14)
            badge = QRect(x, rect.top() + 5, width, max(18, rect.height() - 10))
            painter.setPen(QPen(QColor(border)))
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor(fg))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)
            x += width + 5
        painter.restore()


class EffectComboBox(QComboBox):
    def __init__(self, repository: EffectRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        self.selected_effect_id = EMPTY_EFFECT
        self.setEditable(True)
        self.setMaxVisibleItems(18)
        self.setItemDelegate(EffectItemDelegate(self))
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMinimumWidth(260)
        self._updating = False
        self.lineEdit().textEdited.connect(self.filter_from_user_text)
        self.refresh_filter("", edit_text="")

    def refresh_filter(self, query: str, edit_text: str | None = None) -> None:
        if self._updating:
            return
        current_text = self.currentText() if edit_text is None else edit_text
        self._updating = True
        self.clear()
        for result in self.repository.search(query, limit=max(1, len(self.repository.effects))):
            index = self.count()
            self.addItem(f"{result.entry.id} - {result.entry.name}", result.entry.id)
            self.setItemData(index, result.tag_labels, TAGS_ROLE)
        self.setCurrentIndex(-1)
        self.setEditText(current_text)
        self._updating = False

    def filter_from_user_text(self, query: str) -> None:
        self.selected_effect_id = EMPTY_EFFECT
        self.refresh_filter(query, edit_text=query)
        self.showPopup()

    def set_selected_entry(self, entry: EffectEntry | None) -> None:
        if entry is None:
            self.selected_effect_id = EMPTY_EFFECT
            self.refresh_filter("", edit_text="")
            return
        self.selected_effect_id = entry.id
        self.refresh_filter("", edit_text=entry.display)
        matching_index = self.findData(entry.id)
        if matching_index >= 0:
            self.setCurrentIndex(matching_index)

    def showPopup(self) -> None:
        if self.selected_effect_id > 0 and self.currentText().startswith(f"{self.selected_effect_id} - "):
            self.refresh_filter("", edit_text=self.currentText())
        super().showPopup()


class EffectEditorRow(QWidget):
    def __init__(self, repository: EffectRepository, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        self.selected_effect_id = EMPTY_EFFECT
        self.combo = EffectComboBox(repository)
        self.help_label = QLabel("?")
        self._build_ui(title)
        self.combo.currentIndexChanged.connect(self._on_combo_index_changed)
        self.combo.activated.connect(self._on_combo_activated)
        self.combo.lineEdit().editingFinished.connect(self.commit_current_text)
        self.set_effect(None)

    def _build_ui(self, title: str) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title_label = QLabel(title)
        title_label.setFixedWidth(42)
        self.combo.setPlaceholderText("-1")
        self.help_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.help_label.setFixedWidth(20)
        self.help_label.setFont(QFont("Microsoft YaHei UI", 9, QFont.Weight.DemiBold))

        layout.addWidget(title_label)
        layout.addWidget(self.combo, stretch=1)
        layout.addWidget(self.help_label)

    def _on_combo_index_changed(self, index: int) -> None:
        if self.combo._updating or index < 0:
            return
        self._commit_combo_index(index)

    def _on_combo_activated(self, index: int) -> None:
        if index >= 0:
            self._commit_combo_index(index)

    def _commit_combo_index(self, index: int) -> None:
        effect_id = self.combo.itemData(index)
        if effect_id is None:
            return
        entry = self.repository.maybe_get(int(effect_id))
        if entry is not None:
            self.selected_effect_id = entry.id
            self.combo.selected_effect_id = entry.id
            self.update_help(entry)

    def commit_current_text(self) -> None:
        effect_id = self.effect_id()
        if effect_id <= 0:
            self.selected_effect_id = EMPTY_EFFECT
            self.combo.selected_effect_id = EMPTY_EFFECT
            self.update_help(None)
            return
        entry = self.repository.maybe_get(effect_id)
        if entry is not None:
            self.set_effect(entry)

    def set_effect(self, entry: EffectEntry | None) -> None:
        if entry is None:
            self.selected_effect_id = EMPTY_EFFECT
            self.combo.set_selected_entry(None)
            self.update_help(None)
            return

        self.selected_effect_id = entry.id
        self.combo.set_selected_entry(entry)
        self.update_help(entry)

    def update_help(self, entry: EffectEntry | None) -> None:
        if entry is not None and entry.explanation.strip():
            self.help_label.setToolTip(entry.explanation)
            self.combo.setToolTip(entry.explanation)
            self.help_label.setObjectName("help-active")
            self.help_label.setStyleSheet("color: #344054;")
        else:
            self.help_label.setToolTip("")
            self.combo.setToolTip("")
            self.help_label.setObjectName("help-muted")
            self.help_label.setStyleSheet("color: #98a2b3;")

    def set_slot_enabled(self, enabled: bool) -> None:
        self.combo.setEnabled(enabled)

    def effect_id(self) -> int:
        text = self.combo.currentText().strip()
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
        self.enabled_checkbox: QPushButton | None = None
        self.positive_rows: list[EffectEditorRow] = []
        self.negative_rows: list[EffectEditorRow] = []
        self.effect_editors: list[QComboBox] = []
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
            self.effect_editors.append(row.combo)
            layout.addWidget(row)

        layout.addWidget(QLabel("负面词条"))
        for idx in range(3):
            row = EffectEditorRow(self.repository, f"负{idx + 1}")
            self.negative_rows.append(row)
            self.effect_editors.append(row.combo)
            layout.addWidget(row)

        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #667085;")
        layout.addWidget(self.status_label)

    def set_panel_enabled(self, enabled: bool) -> None:
        if self.enabled_checkbox is not None:
            self.enabled_checkbox.setText("启用" if enabled else "关闭")
        for row in self.positive_rows + self.negative_rows:
            row.set_slot_enabled(enabled)
        self.status_label.setText("未检查" if enabled else "已关闭，跳过检查和写入")
        self.status_label.setStyleSheet("color: #667085;")

    def set_relic(self, slot: RelicSlot) -> None:
        if self.enabled_checkbox is not None:
            self.enabled_checkbox.setChecked(slot.enabled)
        for row, effect_id in zip(self.positive_rows, (slot.positives + [EMPTY_EFFECT] * 3)[:3]):
            row.set_effect(self.repository.maybe_get(effect_id) if effect_id > 0 else None)
            if effect_id > 0 and effect_id not in self.repository.effects:
                row.combo.setEditText(str(effect_id))
        for row, effect_id in zip(self.negative_rows, (slot.negatives + [EMPTY_EFFECT] * 3)[:3]):
            row.set_effect(self.repository.maybe_get(effect_id) if effect_id > 0 else None)
            if effect_id > 0 and effect_id not in self.repository.effects:
                row.combo.setEditText(str(effect_id))

    def to_relic(self) -> RelicSlot:
        return RelicSlot(
            slot_index=self.slot_index,
            enabled=self.enabled_checkbox.isChecked() if self.enabled_checkbox is not None else True,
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
        self.panel_grid_positions: dict[int, tuple[int, int]] = {}
        self.status_label = QLabel("未连接")
        self.symbol_status_label = QLabel("符号未扫描")
        self._build_ui()

    def _build_ui(self) -> None:
        self.setWindowTitle(APP_TITLE)
        self.resize(1360, 860)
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

        normal_header = QLabel("普通遗物")
        deep_header = QLabel("深夜遗物（含负面）")
        for header in (normal_header, deep_header):
            header.setFont(QFont("Microsoft YaHei UI", 11, QFont.Weight.DemiBold))
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(normal_header, 0, 0)
        grid.addWidget(deep_header, 0, 1)

        for index in range(6):
            panel = RelicPanel(index, self.repository)
            self.relic_panels.append(panel)
            if index < 3:
                row, column = index + 1, 0
            else:
                row, column = index - 2, 1
            self.panel_grid_positions[index] = (row, column)
            grid.addWidget(panel, row, column)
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
            elif panel.enabled_checkbox is not None and not panel.enabled_checkbox.isChecked():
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
