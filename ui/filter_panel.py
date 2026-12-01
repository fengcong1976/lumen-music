"""全部歌曲的范围筛选面板：语种 + 标题 / 艺术家 / 专辑勾选。"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.utils import natural_key

from .models import TrackFilterProxy

LANG_ALL = TrackFilterProxy.LANG_ALL
LANG_CHINESE = TrackFilterProxy.LANG_CHINESE
LANG_FOREIGN = TrackFilterProxy.LANG_FOREIGN

PANEL_WIDTH = 740
PANEL_HEIGHT = 470


class _ValueColumn(QWidget):
    """一组「取值 + 勾选框」（标题 / 艺术家 / 专辑各一个）。"""

    changed = Signal()

    def __init__(self, title: str, placeholder: str, parent=None):
        super().__init__(parent)
        self._checked: set[str] = set()
        self._building = False

        card = QFrame(self)
        card.setObjectName("FilterCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card, 1)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(7)

        head = QHBoxLayout()
        head.setSpacing(6)
        label = QLabel(title)
        label.setObjectName("FilterColumnTitle")
        self.count = QLabel("不限")
        self.count.setObjectName("FilterCount")
        self.btn_clear = QPushButton("清空")
        self.btn_clear.setObjectName("LinkButton")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.setFixedHeight(18)
        self.btn_clear.setToolTip(f"取消已勾选的{title}")
        head.addWidget(label)
        head.addWidget(self.count)
        head.addStretch(1)
        head.addWidget(self.btn_clear)
        layout.addLayout(head)

        self.search = QLineEdit()
        self.search.setObjectName("FilterSearch")
        self.search.setPlaceholderText(placeholder)
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.setObjectName("FilterList")
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setWordWrap(False)
        self.list.setUniformItemSizes(True)
        self.list.setMinimumHeight(200)
        layout.addWidget(self.list, 1)

        self.search.textChanged.connect(self._apply_text)
        self.list.itemChanged.connect(self._on_item_changed)
        self.btn_clear.clicked.connect(self.clear_checks)

    # ---------------------------------------------------------------- 数据
    def set_values(self, values) -> None:
        """重建候选值；已勾选但不存在的值自动丢弃。"""
        items = list(values)
        self._checked &= set(items)
        self._building = True
        self.list.clear()
        for value in items:
            item = QListWidgetItem(value)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if value in self._checked
                else Qt.CheckState.Unchecked
            )
            item.setToolTip(value)
            self.list.addItem(item)
        self._building = False
        self._apply_text(self.search.text())
        self._update_count()

    def selected(self) -> set[str]:
        return set(self._checked)

    def clear_checks(self) -> None:
        if not self._checked:
            return
        self._checked.clear()
        self._building = True
        for row in range(self.list.count()):
            self.list.item(row).setCheckState(Qt.CheckState.Unchecked)
        self._building = False
        self._update_count()
        self.changed.emit()

    # ---------------------------------------------------------------- 交互
    def _apply_text(self, text: str) -> None:
        needle = (text or "").strip().lower()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._building:
            return
        if item.checkState() == Qt.CheckState.Checked:
            self._checked.add(item.text())
        else:
            self._checked.discard(item.text())
        self._update_count()
        self.changed.emit()

    def _update_count(self) -> None:
        total = self.list.count()
        if not self._checked:
            self.count.setText("不限")
        else:
            self.count.setText(f"{len(self._checked)}/{total}")


class SongFilterPanel(QFrame):
    """浮层筛选面板：一级语种 + 二级三组勾选。"""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FilterPanel")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedSize(PANEL_WIDTH, PANEL_HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._tracks: list = []
        self._language = LANG_ALL
        self._suppress = False
        self._anchor_rect = QRect()

        self._build()

    # ---------------------------------------------------------------- 界面
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("筛选歌曲")
        title.setObjectName("FilterTitle")
        sub = QLabel("范围只作用于「全部歌曲」；不勾选就是全部")
        sub.setObjectName("FilterSub")
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        self.btn_reset = QPushButton("重置")
        self.btn_reset.setObjectName("GhostButton")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.setFixedSize(58, 28)
        self.btn_reset.setToolTip("语种回到全部，并清空所有勾选")
        head.addWidget(self.btn_reset)
        root.addLayout(head)

        language = QHBoxLayout()
        language.setSpacing(8)
        label = QLabel("语种")
        label.setObjectName("FilterRowLabel")
        language.addWidget(label)
        self.lang_group = QButtonGroup(self)
        self.lang_group.setExclusive(True)
        for text, value in (("全部", LANG_ALL), ("中文", LANG_CHINESE), ("外文", LANG_FOREIGN)):
            button = QPushButton(text)
            button.setObjectName("ChipButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(28)
            button.setMinimumWidth(62)
            button.setChecked(value == LANG_ALL)
            self.lang_group.addButton(button, value)
            language.addWidget(button)
        language.addStretch(1)
        root.addLayout(language)

        columns = QHBoxLayout()
        columns.setSpacing(10)
        self.col_title = _ValueColumn("标题", "搜索标题")
        self.col_artist = _ValueColumn("艺术家", "搜索艺术家")
        self.col_album = _ValueColumn("专辑", "搜索专辑")
        for column in (self.col_title, self.col_artist, self.col_album):
            columns.addWidget(column, 1)
            column.changed.connect(self._on_column_changed)
        root.addLayout(columns, 1)

        footer = QLabel("三组条件同时生效：组内勾多首是「或」，组与组之间是「且」。")
        footer.setObjectName("FilterSub")
        root.addWidget(footer)

        self.lang_group.buttonClicked.connect(self._on_language_clicked)
        self.btn_reset.clicked.connect(self.reset)

    # ---------------------------------------------------------------- 数据
    def set_tracks(self, tracks) -> None:
        """由主窗口在入库 / 打开面板时传入全库曲目。"""
        tracks = list(tracks)
        signature = tuple(track.path for track in tracks)
        if signature == getattr(self, "_signature", None):
            return
        self._signature = signature
        self._tracks = tracks
        self._rebuild_columns()

    def _pool(self) -> list:
        tracks = self._tracks
        if self._language == LANG_CHINESE:
            return [track for track in tracks if TrackFilterProxy.is_chinese(track)]
        if self._language == LANG_FOREIGN:
            return [track for track in tracks if not TrackFilterProxy.is_chinese(track)]
        return list(tracks)

    def _rebuild_columns(self) -> None:
        pool = self._pool()
        self.col_title.set_values(sorted({t.title for t in pool if t.title}, key=natural_key))
        self.col_artist.set_values(
            sorted({t.artist for t in pool if t.artist}, key=natural_key)
        )
        self.col_album.set_values(sorted({t.album for t in pool if t.album}, key=natural_key))

    def selection(self) -> tuple[int, set[str], set[str], set[str]]:
        return (
            self._language,
            self.col_title.selected(),
            self.col_artist.selected(),
            self.col_album.selected(),
        )

    def active_count(self) -> int:
        count = len(self.col_title.selected())
        count += len(self.col_artist.selected())
        count += len(self.col_album.selected())
        if self._language != LANG_ALL:
            count += 1
        return count

    def language_label(self) -> str:
        if self._language == LANG_CHINESE:
            return "中文"
        if self._language == LANG_FOREIGN:
            return "外文"
        return "全部"

    def reset(self) -> None:
        self._language = LANG_ALL
        self._suppress = True
        button = self.lang_group.button(LANG_ALL)
        if button is not None:
            button.setChecked(True)
        self.col_title.clear_checks()
        self.col_artist.clear_checks()
        self.col_album.clear_checks()
        self._suppress = False
        self._rebuild_columns()
        self.changed.emit()

    # ---------------------------------------------------------------- 交互
    def _on_language_clicked(self, button) -> None:
        self._language = self.lang_group.id(button)
        self._rebuild_columns()
        if not self._suppress:
            self.changed.emit()

    def _on_column_changed(self) -> None:
        if not self._suppress:
            self.changed.emit()

    def popup_at(self, anchor: QWidget) -> None:
        """贴在筛选按钮下方展开；作为主窗口子控件，输入框才能正常用中文输入法。"""
        container = self.parentWidget()
        if container is None:
            return
        point = anchor.mapTo(container, QPoint(0, anchor.height() + 6))
        max_x = max(8, container.width() - self.width() - 8)
        max_y = max(8, container.height() - self.height() - 8)
        self.move(min(max(point.x(), 8), max_x), min(max(point.y(), 8), max_y))
        self._anchor_rect = QRect(anchor.mapToGlobal(QPoint(0, 0)), anchor.size())
        self.show()
        self.raise_()

    # ---------------------------------------------------------------- 浮层行为
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def hideEvent(self, event) -> None:  # noqa: N802
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().hideEvent(event)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        """点面板外面或按 Esc 收起。"""
        if not self.isVisible():
            return False
        if event.type() == QEvent.Type.MouseButtonPress:
            global_pos = event.globalPosition().toPoint()
            inside_panel = self.rect().contains(self.mapFromGlobal(global_pos))
            inside_button = self._anchor_rect.contains(global_pos)
            if not inside_panel and not inside_button:
                self.hide()
        elif event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.hide()
            return True
        return False
