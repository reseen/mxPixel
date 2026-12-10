"""mxPixel 主编辑器窗口.

功能：
    - 左侧文件列表（双列：文件名+创建时间，按时间倒序，右键菜单）
    - 右侧编辑区（工具栏 + 图像画板）
    - 工具模式切换（拖动 / 区域模糊 / 水印）
    - 图像操作（马赛克、水印合成、去文字水印、保存/撤销/还原）
    - 自动保存（可配置）
"""

import os
import shutil
from datetime import datetime

# pylint: disable=no-name-in-module
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QSplitter, QButtonGroup, QShortcut,
    QSlider, QFileDialog, QMenu, QTableWidget, QTableWidgetItem, QHeaderView
)
from PyQt5.QtCore import Qt, QPoint, QSize
from PyQt5.QtGui import QPixmap, QImage, QIcon, QFont, QColor, QKeySequence

import cv2  # pylint: disable=import-error
import numpy as np  # pylint: disable=unused-import

from config import ConfigManager
from unmark import remove_watermark  # pylint: disable=import-error
from widgets.image_label import ImageLabel


# ==================== 常量定义 ====================

IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.bmp')
FILENAME_COL_WIDTH = 120
TIME_COL_WIDTH = 120
INITIAL_LEFT_PANEL_WIDTH = 300


class ImageEditor(QMainWindow):  # pylint: disable=too-many-instance-attributes
    """mxPixel 主窗口."""

    def __init__(self):
        super().__init__()
        self.res_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'res'
        )

        self.setWindowTitle("mxPixel")
        self.setWindowIcon(QIcon(os.path.join(self.res_dir, 'pixel.png')))
        self.setGeometry(100, 100, 1200, 800)

        # ---- 读取配置 ----
        self.config = ConfigManager()
        self.work_dir = self.config.read_work_dir()
        self.pixel_size = self.config.read_pixel_size()
        self.backup_dir = self.config.read_backup_dir(self.work_dir)
        os.makedirs(self.backup_dir, exist_ok=True)
        self.watermark_path = self.config.read_watermark_path()
        self.auto_save = self.config.read_auto_save()

        # ---- 状态变量 ----
        self.original_image = None
        self.current_image = None
        self.current_file_path = None
        self.history_stack = []

        # ---- UI 控件引用 ----
        self.file_list = None           # type: ignore[assignment]
        self._hover_row = -1            # type: ignore[assignment]
        self.image_label = None         # type: ignore[assignment]
        self.tool_group = None          # type: ignore[assignment]
        self.btn_drag = None            # type: ignore[assignment]
        self.btn_blur = None            # type: ignore[assignment]
        self.btn_watermark = None       # type: ignore[assignment]
        self.btn_unmark = None          # type: ignore[assignment]
        self.slider = None              # type: ignore[assignment]
        self.slider_label = None        # type: ignore[assignment]
        self.btn_undo = None            # type: ignore[assignment]
        self.btn_save = None            # type: ignore[assignment]
        self.btn_restore = None         # type: ignore[assignment]
        self.btn_config = None          # type: ignore[assignment]

        self._setup_ui()

    # ========== 界面布局 ==========

    def _setup_ui(self):
        """构建主界面"""
        central_widget = QWidget()
        central_widget.setStyleSheet("background-color: #ffffff;")
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setStyleSheet("QSplitter { background-color: #ffffff; }")

        left_panel = self._build_left_panel()
        splitter.addWidget(left_panel)

        right_panel = self._build_right_panel()
        splitter.addWidget(right_panel)

        left_panel.setMinimumWidth(220)
        left_panel.setMaximumWidth(600)
        right_panel.setMinimumWidth(500)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([
            INITIAL_LEFT_PANEL_WIDTH,
            self.width() - INITIAL_LEFT_PANEL_WIDTH
        ])

        main_layout.addWidget(splitter)

    def _build_left_panel(self):
        """构建左侧文件列表面板"""
        panel = QWidget()
        panel.setStyleSheet("background-color: #ffffff;")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 4, 8)
        layout.setSpacing(0)

        self.file_list = self._create_file_list()

        self._hover_row = -1
        self.file_list.setMouseTracking(True)
        self.file_list.cellEntered.connect(self._on_cell_entered)
        self._setup_hover_leave_event()

        self.file_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.file_list.customContextMenuRequested.connect(
            self._show_context_menu
        )

        self._load_image_files()
        self.file_list.currentCellChanged.connect(self.on_row_changed)

        layout.addWidget(self.file_list)
        return panel

    def _create_file_list(self):
        """创建并配置文件列表表格"""
        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(['文件名', '创建时间'])
        table.horizontalHeader().setStretchLastSection(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.setShowGrid(False)
        table.setColumnWidth(0, FILENAME_COL_WIDTH)
        table.setColumnWidth(1, TIME_COL_WIDTH)
        table.setMinimumWidth(200)
        table.setMaximumWidth(600)
        table.setWindowTitle("文件列表")
        table.setStyleSheet(_FILE_LIST_STYLE)
        return table

    def _setup_hover_leave_event(self):
        """为文件列表设置鼠标离开时清除 hover 效果"""
        # pylint: disable=too-few-public-methods
        outer_self = self

        class _HoverTable(QTableWidget):
            def leaveEvent(self, event):  # pylint: disable=invalid-name, missing-docstring
                super().leaveEvent(event)  # pylint: disable=no-member
                if hasattr(outer_self, '_clear_hover'):
                    outer_self._clear_hover()  # pylint: disable=protected-access
        self.file_list.__class__ = _HoverTable

    def _build_right_panel(self):
        """构建右侧编辑区域"""
        panel = QWidget()
        panel.setStyleSheet("background-color: #ffffff;")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 8, 8, 8)

        toolbar = self._build_toolbar()
        layout.addWidget(toolbar)

        self.image_label = ImageLabel(self)
        self.image_label.setText("请选择图片进行编辑")
        hint_font = QFont("Microsoft YaHei", -1)
        hint_font.setBold(True)
        self.image_label.setFont(hint_font)
        self.image_label.setStyleSheet("color: #999999;")

        self.image_label.on_selection_finished = self.on_selection_finished
        self.image_label.on_watermark_place = self.on_watermark_place
        self.image_label.on_watermark_zoomed = self.on_watermark_zoomed

        self.image_label.load_watermark(self.watermark_path)

        layout.addWidget(self.image_label, stretch=1)
        return panel

    def _build_toolbar(self):
        """构建工具栏（工具按钮组 + 操作按钮 + 滑块）"""
        widget = QWidget()
        widget.setStyleSheet("background-color: #ffffff;")
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 10)

        action_btn_style = (
            "QPushButton { border: none; background-color: transparent; "
            "padding: 0px; }"
            "QPushButton:hover { background-color: #e8e8e8; "
            "border-radius: 4px; }"
            "QPushButton:pressed { background-color: #d0d0d0; "
            "border-radius: 4px; }"
        )

        self.tool_group = QButtonGroup()
        self.tool_group.setExclusive(True)

        self.btn_drag = self._create_tool_button(
            'drag_select.png', 'drag.png',
            "拖动 (Alt+1)", checked=True
        )
        self.btn_blur = self._create_tool_button(
            'blur.png', 'blur.png',
            "区域模糊 (Alt+2)"
        )
        self.btn_watermark = self._create_tool_button(
            'watermark.png', 'watermark.png',
            "水印 (Alt+3)"
        )

        for btn in (self.btn_drag, self.btn_blur, self.btn_watermark):
            self.tool_group.addButton(btn)
            layout.addWidget(btn)

        self.btn_unmark = self._create_action_button(
            'unmark.png', "去文字水印 (Alt+4)", action_btn_style
        )
        layout.addWidget(self.btn_unmark)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(1)
        self.slider.setMaximum(100)
        self.slider.setValue(self.pixel_size)
        self.slider.setMinimumWidth(120)
        self.slider.setMaximumWidth(180)
        self.slider.setStyleSheet(_SLIDER_STYLE)

        self.slider_label = QLabel(str(self.pixel_size))
        self.slider_label.setMinimumWidth(40)
        slider_font = QFont("Microsoft YaHei", -1)
        slider_font.setBold(True)
        self.slider_label.setFont(slider_font)
        self.slider_label.setStyleSheet("color: #999999;")
        self.slider.hide()
        self.slider_label.hide()

        layout.addWidget(self.slider)
        layout.addWidget(self.slider_label)
        layout.addStretch()

        self.btn_undo = self._create_action_button(
            'undo.png', "撤销 (Ctrl+Z)", action_btn_style
        )
        self.btn_save = self._create_action_button(
            'save.png', "保存 (Ctrl+S)", action_btn_style
        )
        self.btn_restore = self._create_action_button(
            'restore.png', "还原 (Ctrl+R)", action_btn_style
        )
        self.btn_config = self._create_action_button(
            'configure.png', "配置", action_btn_style
        )

        for btn in (
            self.btn_undo, self.btn_save,
            self.btn_restore, self.btn_config
        ):
            layout.addWidget(btn)

        self.btn_unmark.clicked.connect(self.on_remove_watermark)
        self.btn_undo.clicked.connect(self.on_undo)
        self.btn_save.clicked.connect(self.on_save_image)
        self.btn_restore.clicked.connect(self.on_restore_image)
        self.btn_config.clicked.connect(self.on_open_config)

        QShortcut(QKeySequence("Alt+1"), self,
                  lambda: [
                      self.btn_drag.setChecked(True),
                      self.on_tool_changed(self.btn_drag)
                  ])
        QShortcut(QKeySequence("Alt+2"), self,
                  lambda: [
                      self.btn_blur.setChecked(True),
                      self.on_tool_changed(self.btn_blur)
                  ])
        QShortcut(QKeySequence("Alt+3"), self,
                  lambda: [
                      self.btn_watermark.setChecked(True),
                      self.on_tool_changed(self.btn_watermark)
                  ])
        QShortcut(QKeySequence("Alt+4"), self, self.on_remove_watermark)
        QShortcut(QKeySequence("Ctrl+Z"), self, self.on_undo)
        QShortcut(QKeySequence("Ctrl+S"), self, self.on_save_image)
        QShortcut(QKeySequence("Ctrl+R"), self, self.on_restore_image)

        self.tool_group.buttonClicked.connect(self.on_tool_changed)
        self.slider.valueChanged.connect(self.on_slider_changed)

        return widget

    def _create_tool_button(self, select_icon, normal_icon,
                            tooltip, checked=False):
        """创建工具模式图标按钮"""
        btn = QPushButton()
        btn.setCheckable(True)
        btn.setChecked(checked)
        icon_name = select_icon if checked else normal_icon
        btn.setIcon(QIcon(os.path.join(self.res_dir, icon_name)))
        btn.setIconSize(QSize(24, 24))
        btn.setToolTip(tooltip)
        btn.setFixedSize(32, 32)
        btn.setStyleSheet("""
            QPushButton {
                border: none;
                background-color: transparent;
                padding: 0px;
            }
        """)
        return btn

    def _create_action_button(self, icon_name, tooltip, style):
        """创建操作按钮（撤销/保存/还原/配置）"""
        btn = QPushButton()
        btn.setIcon(QIcon(os.path.join(self.res_dir, icon_name)))
        btn.setIconSize(QSize(24, 24))
        btn.setToolTip(tooltip)
        btn.setFixedSize(32, 32)
        btn.setStyleSheet(style)
        return btn

    # ========== 文件列表操作 ==========

    def _load_image_files(self):
        """扫描工作目录，加载图片到文件列表（按时间倒序）"""
        if not self.work_dir or not os.path.exists(self.work_dir):
            return

        file_info_list = []
        for f in os.listdir(self.work_dir):
            if f.lower().endswith(IMAGE_EXTENSIONS):
                full_path = os.path.join(self.work_dir, f)
                ctime = os.path.getctime(full_path)
                file_info_list.append((f, ctime))

        file_info_list.sort(key=lambda x: x[1], reverse=True)

        self.file_list.setRowCount(len(file_info_list))
        for row, (filename, ctime) in enumerate(file_info_list):
            item_name = QTableWidgetItem(filename)
            item_name.setToolTip(
                os.path.join(self.work_dir, filename)
            )
            self.file_list.setItem(row, 0, item_name)

            time_str = datetime.fromtimestamp(ctime).strftime(
                '%Y-%m-%d %H:%M'
            )
            item_time = QTableWidgetItem(time_str)
            time_font = QFont()
            time_font.setPointSize(8)
            item_time.setFont(time_font)
            item_time.setTextAlignment(Qt.AlignCenter)
            item_time.setForeground(QColor('#999999'))
            self.file_list.setItem(row, 1, item_time)

    def _show_context_menu(self, pos):
        """显示文件列表右键菜单"""
        menu = QMenu(self)
        menu.setStyleSheet(_CONTEXT_MENU_STYLE)

        action_refresh = menu.addAction(
            QIcon(os.path.join(self.res_dir, 'refresh.png')), "刷新列表"
        )
        action_gallery = menu.addAction(
            QIcon(os.path.join(self.res_dir, 'library.png')), "打开图库"
        )
        menu.addSeparator()
        action_folder = menu.addAction(
            QIcon(os.path.join(self.res_dir, 'folder.png')),
            "打开文件夹"
        )

        selected_action = menu.exec_(self.file_list.mapToGlobal(pos))
        if selected_action == action_refresh:
            self._refresh_file_list()
        elif selected_action == action_gallery:
            self._open_gallery()
        elif selected_action == action_folder:
            self._open_folder()

    def _on_cell_entered(self, row, _col):
        """鼠标进入单元格时更新整行 hover 高亮"""
        if row == self._hover_row:
            return
        prev = self._hover_row
        self._hover_row = row
        current_row = self.file_list.currentRow()
        if 0 <= prev < self.file_list.rowCount() and prev != current_row:
            for c in range(self.file_list.columnCount()):
                item = self.file_list.item(prev, c)
                if item:
                    item.setBackground(Qt.white)
        if row >= 0 and row != current_row:
            for c in range(self.file_list.columnCount()):
                item = self.file_list.item(row, c)
                if item:
                    item.setBackground(QColor('#f5f5f5'))

    def _clear_hover(self):
        """清除当前 hover 行的背景色"""
        if self._hover_row >= 0 \
                and self._hover_row != self.file_list.currentRow():
            for c in range(self.file_list.columnCount()):
                item = self.file_list.item(self._hover_row, c)
                if item:
                    item.setBackground(Qt.white)

    def _refresh_file_list(self):
        """重新加载文件列表"""
        self.file_list.clear()
        self._load_image_files()

    def _open_gallery(self):
        """弹出文件夹选择器，切换图库目录"""
        new_dir = QFileDialog.getExistingDirectory(
            self, "选择图库文件夹",
            os.path.join(os.path.expanduser("~"), "Desktop")
        )
        if not new_dir:
            return
        self.work_dir = new_dir
        self.backup_dir = self.config.read_backup_dir(new_dir)
        os.makedirs(self.backup_dir, exist_ok=True)
        self.config.update_work_dir(new_dir)
        self.file_list.clear()
        self._load_image_files()

    def _open_folder(self):
        """用资源管理器打开当前工作目录"""
        if self.work_dir and os.path.exists(self.work_dir):
            os.startfile(self.work_dir)

    # ========== 图像操作 ==========

    def on_row_changed(self, row, _col, prev_row, _prev_col):
        """表格行选择变化 -> 加载对应图像"""
        if row < 0:
            return
        item = self.file_list.item(row, 0)
        prev_item = self.file_list.item(prev_row, 0) if prev_row >= 0 else None
        self.on_image_selected(item, prev_item)

    def on_image_selected(self, current, _previous):
        """选中图像：读取并用 OpenCV 加载显示（自动保存前一张图）"""
        self._auto_save_if_needed()

        if current is None:
            return

        file_path = os.path.join(self.work_dir, current.text())
        if not os.path.exists(file_path):
            filename = os.path.basename(file_path)
            self.image_label.setText(f"无法读取图像\n{filename}")
            return

        self.current_file_path = file_path

        img = cv2.imdecode(  # pylint: disable=no-member
            np.fromfile(file_path, dtype=np.uint8),
            cv2.IMREAD_COLOR  # pylint: disable=no-member
        )  # pylint: disable=no-member
        if img is None:
            filename = os.path.basename(file_path)
            self.image_label.setText(f"无法读取图像\n{filename}")
            return

        img_rgb = cv2.cvtColor(  # pylint: disable=no-member
            img,
            cv2.COLOR_BGR2RGB  # pylint: disable=no-member
        )  # pylint: disable=no-member

        self.original_image = img.copy()
        self.current_image = img.copy()
        self.history_stack.clear()

        canvas_w = self.image_label.width() or 900
        canvas_h = self.image_label.height() or 700
        display_img = self._scale_image(
            img_rgb, max_width=canvas_w, max_height=canvas_h
        )

        height, width = display_img.shape[:2]
        qimage = QImage(
            display_img.data, width, height,
            3 * width, QImage.Format_RGB888
        )
        pixmap = QPixmap.fromImage(qimage)
        self.image_label.set_image_pixmap(pixmap)

    def on_selection_finished(self, original_coords):
        """选区完成回调：执行马赛克处理"""
        x1, y1, x2, y2 = original_coords
        if self.btn_blur.isChecked():
            self.apply_mosaic(x1, y1, x2, y2)

    def on_watermark_place(self, display_coords):
        """水印放置回调：将水印合成到图像上"""
        place_x, place_y, wm_w, wm_h = display_coords

        ratio = self.image_label.get_scale_ratio()
        if ratio is None or self.current_image is None:
            return

        scale_x, scale_y = ratio
        offset_x, offset_y = self.image_label._get_image_offset()  # pylint: disable=protected-access
        orig_x = int((place_x - offset_x) / scale_x)
        orig_y = int((place_y - offset_y) / scale_y)
        orig_w = int(wm_w / scale_x)
        orig_h = int(wm_h / scale_y)

        self.apply_watermark(orig_x, orig_y, orig_w, orig_h)

    def apply_watermark(self, x, y, w, h):  # pylint: disable=too-many-locals
        """将 PNG 水印（带 alpha 通道）合成到当前图像"""
        if self.current_image is None or not os.path.exists(self.watermark_path):
            return

        self.history_stack.append(self.current_image.copy())

        wm_bgra = cv2.imdecode(  # pylint: disable=no-member
            np.fromfile(self.watermark_path, dtype=np.uint8),
            cv2.IMREAD_UNCHANGED  # pylint: disable=no-member
        )
        if wm_bgra is None:
            return

        need_resize = (wm_bgra.shape[0] != h or wm_bgra.shape[1] != w)
        wm_resized = (
            cv2.resize(wm_bgra, (w, h),  # pylint: disable=no-member
                       interpolation=cv2.INTER_AREA)  # pylint: disable=no-member
            if need_resize else wm_bgra
        )

        img = self.current_image
        img_h, img_w = img.shape[:2]

        x1, y1 = max(0, min(x, img_w - 1)), max(0, min(y, img_h - 1))
        x2, y2 = min(x + w, img_w), min(y + h, img_h)

        wm_crop = wm_resized[
            y1 - y:(y1 - y) + (y2 - y1), x1 - x:(x1 - x) + (x2 - x1)
        ]
        if wm_crop.size == 0 or wm_crop.shape[0] <= 0 \
                or wm_crop.shape[1] <= 0:
            return

        if wm_crop.shape[2] == 4:
            alpha = wm_crop[:, :, 3].astype(float) / 255.0
            rgb_part = wm_crop[:, :, :3]
        else:
            alpha = np.full((wm_crop.shape[0], wm_crop.shape[1]), 0.5)
            rgb_part = wm_crop

        roi = img[y1:y2, x1:x2].astype(float)
        blended = (
            rgb_part.astype(float) * alpha[:, :, np.newaxis]
            + roi * (1.0 - alpha[:, :, np.newaxis])
        )
        img[y1:y2, x1:x2] = blended.clip(0, 255).astype(np.uint8)

        self._update_display()

    def apply_mosaic(self, x1, y1, x2, y2):
        """对指定区域应用马赛克效果"""
        if self.current_image is None:
            return

        self.history_stack.append(self.current_image.copy())

        pixel_size = self.pixel_size
        img = self.current_image
        h, w = img.shape[:2]

        x1, y1 = max(0, min(x1, w - 1)), max(0, min(y1, h - 1))
        x2, y2 = max(0, min(x2, w - 1)), max(0, min(y2, h - 1))

        for y_idx in range(y1, y2 + 1, pixel_size):
            for x_idx in range(x1, x2 + 1, pixel_size):
                block = img[y_idx:min(y_idx + pixel_size, y2 + 1),
                           x_idx:min(x_idx + pixel_size, x2 + 1)]
                if block.size > 0:
                    img[y_idx:min(y_idx + pixel_size, y2 + 1),
                        x_idx:min(x_idx + pixel_size, x2 + 1)] = \
                        block.mean(axis=(0, 1)).astype(int)

        self._update_display()

    def on_remove_watermark(self):
        """切换到拖动模式并去除当前图像中的斜向浅灰半透明文字水印"""
        if not self.btn_drag.isChecked():
            self.btn_drag.setChecked(True)
            self.on_tool_changed(self.btn_drag)

        if self.current_image is None:
            return

        self.history_stack.append(self.current_image.copy())
        self.current_image = remove_watermark(self.current_image)
        self._update_display()

    # ========== 显示与缩放辅助 ==========

    def _scale_image(self, img, max_width=900, max_height=600):
        """按比例缩放图像以适应画板"""
        h, w = img.shape[:2]
        scale = min(max_width / w, max_height / h)
        return cv2.resize(  # pylint: disable=no-member
            img, (int(w * scale), int(h * scale)),
            interpolation=cv2.INTER_AREA  # pylint: disable=no-member
        )

    def _update_display(self):
        """根据当前图像更新画布显示（保留拖动位置）"""
        if self.current_image is None:
            return
        img_rgb = cv2.cvtColor(  # pylint: disable=no-member
            self.current_image,
            cv2.COLOR_BGR2RGB  # pylint: disable=no-member
        )  # pylint: disable=no-member
        canvas_w = self.image_label.width() or 900
        canvas_h = self.image_label.height() or 700
        display_img = self._scale_image(
            img_rgb, max_width=canvas_w, max_height=canvas_h
        )
        height, width = display_img.shape[:2]
        qimage = QImage(
            display_img.data, width, height,
            3 * width, QImage.Format_RGB888
        )
        pixmap = QPixmap.fromImage(qimage)
        self.image_label.update_image_data(pixmap)

    # ========== 文件操作 ==========

    def on_undo(self):
        """撤销上一次编辑"""
        if not self.history_stack:
            return
        self.current_image = self.history_stack.pop()

        if len(self.history_stack) == 0 and self.original_image is not None:
            self.current_image = self.original_image.copy()

        self._update_display()

    def on_save_image(self):
        """保存当前图像：先备份原文件，再覆盖保存"""
        if self.current_image is None or self.current_file_path is None:
            return

        filename = os.path.basename(self.current_file_path)
        backup_path = os.path.join(self.backup_dir, filename)

        if not os.path.exists(backup_path):
            os.makedirs(self.backup_dir, exist_ok=True)
            shutil.copy2(self.current_file_path, backup_path)

        ext = os.path.splitext(self.current_file_path)[1]
        cv2.imencode(ext, self.current_image)[1].tofile(  # pylint: disable=no-member
            self.current_file_path
        )

    def on_restore_image(self):
        """从备份恢复原图并重新加载"""
        if self.current_file_path is None:
            return

        backup_path = os.path.join(
            self.backup_dir, os.path.basename(self.current_file_path)
        )
        if not os.path.exists(backup_path):
            return

        shutil.copy2(backup_path, self.current_file_path)
        row = self.file_list.currentRow()
        if row >= 0:
            item = self.file_list.item(row, 0)
            if item is not None:
                self.on_image_selected(item, None)

    def on_open_config(self):
        """打开配置文件"""
        config_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), 'res', 'config.ini'
        )
        os.startfile(config_path)

    def _auto_save_if_needed(self):
        """如果 auto_save 开启且有未保存编辑，则自动保存"""
        if not self.auto_save or not self.history_stack:
            return
        if self.current_image is None or self.current_file_path is None:
            return
        self.on_save_image()

    # ========== 工具/滑块事件 ==========

    def on_tool_changed(self, button):
        """工具模式切换：更新图标、控制滑块显示/隐藏及范围"""
        icons_map = {
            'btn_drag': ('drag_select.png', 'drag.png'),
            'btn_blur': ('blur_select.png', 'blur.png'),
            'btn_watermark': ('watermark_select.png', 'watermark.png'),
        }
        for attr, (sel_icon, norm_icon) in icons_map.items():
            btn = getattr(self, attr)
            is_selected = btn == button
            icon = sel_icon if is_selected else norm_icon
            btn.setIcon(QIcon(os.path.join(self.res_dir, icon)))

        if button == self.btn_drag:
            self.slider.hide()
            self.slider_label.hide()
        elif button == self.btn_blur:
            self.slider.show()
            self.slider_label.show()
            self.slider.setRange(1, 100)
            self.slider.setValue(self.pixel_size)
            self.on_slider_changed(self.pixel_size)
        elif button == self.btn_watermark:
            self.slider.show()
            self.slider_label.show()
            self.slider.setRange(10, 1000)
            if self.image_label.watermark_pixmap is not None:
                val = int(self.image_label.wm_zoom_level * 100)
                self.slider.setValue(val)
                self.on_slider_changed(val)

        self.image_label.update()

    def on_slider_changed(self, value):
        """滑块值变化：根据当前模式更新参数"""
        mode = None
        if self.btn_blur.isChecked():
            mode = 'blur'
        elif self.btn_watermark.isChecked():
            mode = 'watermark'

        if mode == 'blur':
            self.pixel_size = value
            self.slider_label.setText(str(value))
        elif mode == 'watermark':
            zoom = value / 100.0
            self.image_label.wm_zoom_level = zoom
            base_w = self.image_label.watermark_pixmap.width()
            base_h = self.image_label.watermark_pixmap.height()
            new_w, new_h = int(base_w * zoom), int(base_h * zoom)
            self.image_label.watermark_display = \
                self.image_label.watermark_pixmap.scaled(
                    new_w, new_h, Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            if self.image_label.watermark_mouse_pos is not None:
                pos = self.image_label.mapFromGlobal(self.cursor().pos())
                self.image_label.watermark_mouse_pos = QPoint(
                    pos.x() - new_w // 2, pos.y() - new_h // 2
                )
            self.image_label.update()
            self.slider_label.setText(f"{value}%")

    def on_watermark_zoomed(self, zoom_level):
        """水印滚轮缩放时同步滑块和标签（不触发 valueChanged）"""
        self.slider.blockSignals(True)
        self.slider.setValue(int(zoom_level * 100))
        self.slider.blockSignals(False)
        self.slider_label.setText(f"{int(zoom_level * 100)}%")

    # ========== 窗口事件 ==========

    def closeEvent(self, event):  # pylint: disable=invalid-name
        """关闭时自动保存"""
        self._auto_save_if_needed()
        event.accept()


# ==================== 样式常量 ====================

_FILE_LIST_STYLE = """
QTableWidget {
    margin: 0;
    padding: 0;
    background-color: #ffffff;
    border: none;
    outline: none;
    font-family: "Microsoft YaHei";
    font-size: 13px;
    color: #555555;
}
QHeaderView {
    font-family: "Microsoft YaHei";
    font-size: 12px;
    font-weight: bold;
    color: #777777;
    background-color: #f8f8f8;
    border: none;
    border-bottom: 1px solid #e0e0e0;
    padding: 4px 2px 4px 6px;
}
QTableWidget::item {
    padding: 4px 4px;
    border: none;
    outline: none;
    background-color: transparent;
}
QTableWidget::item:selected {
    background-color: #e0e0e0;
    color: #333333;
    border: none;
    outline: none;
}
QScrollBar:vertical {
    width: 6px; margin: 0px; background-color: transparent;
}
QScrollBar::handle:vertical {
    min-height: 30px; background-color: #d0d0d0; border-radius: 3px;
}
QScrollBar::handle:vertical:hover { background-color: #b0b0b0; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background-color: transparent; }
QScrollBar:horizontal {
    height: 6px; margin: 0px; background-color: transparent;
}
QScrollBar::handle:horizontal {
    min-width: 30px; background-color: #d0d0d0; border-radius: 3px;
}
QScrollBar::handle:horizontal:hover { background-color: #b0b0b0; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background-color: transparent; }
"""

_CONTEXT_MENU_STYLE = """
QMenu {
    font-family: "Microsoft YaHei";
    color: #555555;
    background-color: #ffffff;
    border: 1px solid #e0e0e0;
    border-radius: 0px;
    padding: 2px 0px 2px 8px;
}
QMenu::item { padding: 3px 3px 3px 0px; border-radius: 2px; }
QMenu::item:selected { background-color: #e8e8e8; }
"""

_SLIDER_STYLE = """
QSlider::groove:horizontal {
    height: 4px; background-color: #e0e0e0; border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -5px 0;
    background-color: #999999; border-radius: 7px; border: none;
}
QSlider::handle:horizontal:hover { background-color: #777777; }
QSlider::sub-page:horizontal { background-color: #bbbbbb; border-radius: 2px; }
QSlider::add-page:horizontal { background-color: #e8e8e8; border-radius: 2px; }
"""
