"""ImageLabel 控件 - 自定义图像画板。

功能：
    - 图像显示与拖动平移
    - 鼠标滚轮缩放（以鼠标位置为中心）
    - 矩形选区（用于区域模糊）
    - 水印预览（跟随鼠标，滚轮调整大小）
    - 右键菜单（重置位置+切换拖动模式）
    - 坐标映射（显示坐标 <-> 原始图像坐标）
"""

# pylint: disable=no-name-in-module
from PyQt5.QtWidgets import QLabel
from PyQt5.QtCore import Qt, QPoint, QRect
from PyQt5.QtGui import QPixmap, QPainter, QPen, QFont


class ImageLabel(QLabel):  # pylint: disable=too-many-instance-attributes
    """支持鼠标选区、拖动、缩放和水印预览的图像显示控件。

    通过回调函数与父窗口通信：
        on_selection_finished(original_coords)  - 选区完成时调用
        on_watermark_place(display_coords)      - 水印放置时调用
        on_watermark_zoomed(zoom_level)         - 水印缩放时同步滑块
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.editor = parent  # 父窗口引用，用于获取工具模式等状态

        self.setMouseTracking(True)

        self.setStyleSheet("""
            QLabel {
                background-color: #ffffff;
                color: #666666;
                font-size: 16px;
                min-height: 400px;
            }
        """)

        # --- 选区状态 ---
        self.selection_start = None
        self.selection_end = None
        self.is_selecting = False
        self.current_pixmap = None

        # --- 拖动状态 ---
        self.image_pos = QPoint(0, 0)
        self.is_dragging_image = False
        self.drag_start_pos = None
        self.drag_start_image_pos = None

        # --- 缩放状态 ---
        self.base_pixmap = None       # 基准图像（初始加载时）
        self.zoom_level = 1.0          # 缩放级别 (0.1 ~ 10.0)

        # --- 水印状态 ---
        self.watermark_pixmap = None   # 原始水印像素图
        self.watermark_display = None  # 当前缩放后的水印
        self.watermark_mouse_pos = None
        self.wm_zoom_level = 1.0       # 水印缩放级别

        # 回调函数
        self.on_selection_finished = None
        self.on_watermark_zoomed = None

    # ========== 公共方法 ==========

    def set_image_pixmap(self, pixmap):
        """设置显示的图像，重置位置到居中和缩放级别"""
        self.base_pixmap = pixmap
        self.current_pixmap = pixmap
        self.zoom_level = 1.0
        if self.width() > 0 and self.height() > 0:
            cx = (self.width() - pixmap.width()) // 2
            cy = (self.height() - pixmap.height()) // 2
            self.image_pos = QPoint(cx, cy)
        else:
            self.image_pos = QPoint(0, 0)
        self.update()

    def load_watermark(self, path):
        """加载水印 PNG 图片（带 alpha 通道）"""
        wm = QPixmap(path)
        if not wm.isNull():
            self.watermark_pixmap = wm
            self.watermark_display = wm
            self.wm_zoom_level = 1.0
        else:
            self.watermark_pixmap = None
            self.watermark_display = None

    def update_image_data(self, pixmap):
        """更新图像数据但保留当前位置和缩放级别（编辑后刷新用）"""
        self.base_pixmap = pixmap
        self._apply_zoom()

    def get_current_tool_mode(self):
        """获取当前工具模式: 'drag' | 'blur' | 'watermark' | None"""
        if self.editor is None:
            return None
        if self.editor.btn_drag.isChecked():
            return 'drag'
        if self.editor.btn_blur.isChecked():
            return 'blur'
        if self.editor.btn_watermark.isChecked():
            return 'watermark'
        return None

    def get_scale_ratio(self):
        """获取显示图像与原始图像的比例 (scale_x, scale_y)，失败返回 None"""
        if self.editor is None or self.editor.current_image is None:
            return None
        if self.current_pixmap is None:
            return None
        orig_h, orig_w = self.editor.current_image.shape[:2]
        display_w = self.current_pixmap.width()
        display_h = self.current_pixmap.height()
        return display_w / orig_w, display_h / orig_h

    def map_to_original(self, display_rect):
        """将显示坐标映射回原始图像坐标 (x1, y1, x2, y2)"""
        ratio = self.get_scale_ratio()
        if ratio is None:
            return None
        offset_x, offset_y = self._get_image_offset()
        scale_x, scale_y = ratio
        return (
            int((display_rect.left() - offset_x) / scale_x),
            int((display_rect.top() - offset_y) / scale_y),
            int((display_rect.right() - offset_x) / scale_x),
            int((display_rect.bottom() - offset_y) / scale_y),
        )

    def reset_image_position(self):
        """重置图像位置到画板中心"""
        if self.current_pixmap and self.width() > 0 and self.height() > 0:
            cx = (self.width() - self.current_pixmap.width()) // 2
            cy = (self.height() - self.current_pixmap.height()) // 2
            self.image_pos = QPoint(cx, cy)
            self.update()

    # ========== 内部方法 ==========

    def _get_image_offset(self):
        """获取图像在画板中的左上角偏移"""
        return self.image_pos.x(), self.image_pos.y()

    def _is_on_image(self, pos):
        """检查点是否在图像区域内"""
        if self.current_pixmap is None:
            return False
        img_rect = QRect(
            self.image_pos.x(), self.image_pos.y(),
            self.current_pixmap.width(), self.current_pixmap.height()
        )
        return img_rect.contains(pos)

    def _get_selection_rect(self):
        """获取标准化的选区矩形"""
        if not self.selection_start or not self.selection_end:
            return None
        start = self.selection_start
        end = self.selection_end
        return QRect(
            min(start.x(), end.x()),
            min(start.y(), end.y()),
            abs(start.x() - end.x()),
            abs(start.y() - end.y())
        )

    def _apply_zoom(self, keep_center=None, old_img_offset=(0, 0), old_zoom=1.0):
        """根据 zoom_level 从 base_pixmap 生成新的 current_pixmap 并调整位置"""
        if self.base_pixmap is None:
            return
        base_w = self.base_pixmap.width()
        base_h = self.base_pixmap.height()
        new_w = int(base_w * self.zoom_level)
        new_h = int(base_h * self.zoom_level)

        self.current_pixmap = self.base_pixmap.scaled(
            new_w, new_h, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )

        if keep_center is not None:
            scale_factor = self.zoom_level / old_zoom if old_zoom != 0 else 1.0
            new_x = int(keep_center.x() - old_img_offset[0] * scale_factor)
            new_y = int(keep_center.y() - old_img_offset[1] * scale_factor)
            self.image_pos = QPoint(new_x, new_y)

        self.update()

    # ========== Qt 事件（覆写方法保持原名以匹配 Qt 签名）==========

    def mousePressEvent(self, event):  # pylint: disable=invalid-name
        """鼠标按下：根据当前模式开始拖动/选区/放置水印"""
        if event.button() == Qt.LeftButton and self.current_pixmap is not None:
            pos = event.pos()
            mode = self.get_current_tool_mode()

            if mode == 'drag' and self._is_on_image(pos):
                self.is_dragging_image = True
                self.drag_start_pos = pos
                self.drag_start_image_pos = QPoint(self.image_pos)

            elif mode == 'watermark':
                if self.watermark_display is not None and self._is_on_image(pos):
                    wm_w = self.watermark_display.width()
                    wm_h = self.watermark_display.height()
                    place_x = pos.x() - wm_w // 2
                    place_y = pos.y() - wm_h // 2
                    if self.editor.on_watermark_place:
                        self.editor.on_watermark_place(
                            (place_x, place_y, wm_w, wm_h)
                        )

            elif mode in ('blur',):  # 选区模式
                if self._is_on_image(pos):
                    self.is_selecting = True
                    self.selection_start = pos
                    self.selection_end = pos

    def mouseMoveEvent(self, event):  # pylint: disable=invalid-name
        """鼠标移动：更新选区、移动图像或水印跟随"""
        pos = event.pos()
        mode = self.get_current_tool_mode()

        if mode == 'watermark' and self.watermark_display is not None:
            wm_w = self.watermark_display.width()
            wm_h = self.watermark_display.height()
            self.watermark_mouse_pos = QPoint(
                pos.x() - wm_w // 2, pos.y() - wm_h // 2
            )
            self.update()
            return

        if self.is_dragging_image and self.drag_start_pos:
            dx = pos.x() - self.drag_start_pos.x()
            dy = pos.y() - self.drag_start_pos.y()
            self.image_pos.setX(self.drag_start_image_pos.x() + dx)
            self.image_pos.setY(self.drag_start_image_pos.y() + dy)
            self.update()

        elif self.is_selecting and self.selection_start:
            self.selection_end = pos
            self.update()

    def mouseReleaseEvent(self, event):  # pylint: disable=invalid-name
        """鼠标抬起：结束选区并触发回调"""
        if event.button() != Qt.LeftButton:
            return

        if self.is_dragging_image:
            self.is_dragging_image = False
            self.drag_start_pos = None
            self.drag_start_image_pos = None

        elif self.is_selecting:
            self.is_selecting = False
            rect = self._get_selection_rect()
            self.selection_start = None
            self.selection_end = None
            self.update()

            if rect and rect.width() > 2 and rect.height() > 2:
                if self.on_selection_finished:  # pylint: disable=not-callable
                    original_coords = self.map_to_original(rect)
                    if original_coords:
                        self.on_selection_finished(  # pylint: disable=not-callable
                            original_coords
                        )

    def leaveEvent(self, _event):  # pylint: disable=invalid-name
        """鼠标离开控件时清除水印跟随位置"""
        self.watermark_mouse_pos = None
        self.update()

    def resizeEvent(self, event):  # pylint: disable=invalid-name
        """窗口尺寸变化时保持图像相对于画板中心的位置"""
        super().resizeEvent(event)
        old_size = event.oldSize()
        new_size = event.size()

        if old_size.width() <= 0 or old_size.height() <= 0:
            if self.current_pixmap is not None:
                cx = (self.width() - self.current_pixmap.width()) // 2
                cy = (self.height() - self.current_pixmap.height()) // 2
                self.image_pos = QPoint(cx, cy)
            return

        if self.current_pixmap is None:
            return

        old_cx = old_size.width() / 2.0
        old_cy = old_size.height() / 2.0
        img_cx = self.image_pos.x() + self.current_pixmap.width() / 2.0
        img_cy = self.image_pos.y() + self.current_pixmap.height() / 2.0
        new_cx = new_size.width() / 2.0
        new_cy = new_size.height() / 2.0

        new_img_cx = new_cx + (img_cx - old_cx)
        new_img_cy = new_cy + (img_cy - old_cy)

        self.image_pos = QPoint(
            int(new_img_cx - self.current_pixmap.width() / 2.0),
            int(new_img_cy - self.current_pixmap.height() / 2.0)
        )
        self.update()

    def contextMenuEvent(self, _event):  # pylint: disable=invalid-name
        """右键菜单：还原图像到初始位置，切换回拖动模式"""
        if self.base_pixmap is None:
            return

        if self.editor is not None and not self.editor.btn_drag.isChecked():
            self.editor.btn_drag.setChecked(True)
            self.editor.on_tool_changed(self.editor.btn_drag)

        self.reset_image_position()

    def wheelEvent(self, event):  # pylint: disable=invalid-name
        """鼠标滚轮事件：缩放图像或水印（以鼠标位置为中心）"""
        mouse_pos = event.pos()
        mode = self.get_current_tool_mode()

        if mode == 'watermark' and self.watermark_pixmap is not None:
            delta = event.angleDelta().y()
            new_zoom = (
                self.wm_zoom_level * 1.05 if delta > 0
                else self.wm_zoom_level / 1.05
            )
            new_zoom = max(0.1, min(10.0, new_zoom))
            if abs(new_zoom - self.wm_zoom_level) < 0.001:
                return

            base_w = self.watermark_pixmap.width()
            base_h = self.watermark_pixmap.height()
            new_w = int(base_w * new_zoom)
            new_h = int(base_h * new_zoom)
            self.wm_zoom_level = new_zoom
            self.watermark_display = self.watermark_pixmap.scaled(
                new_w, new_h, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.watermark_mouse_pos = QPoint(
                mouse_pos.x() - new_w // 2, mouse_pos.y() - new_h // 2
            )
            self.update()

            if self.on_watermark_zoomed:  # pylint: disable=not-callable
                self.on_watermark_zoomed(  # pylint: disable=not-callable
                    self.wm_zoom_level
                )
            return

        if self.base_pixmap is None:
            return

        delta = event.angleDelta().y()
        new_zoom = (
            self.zoom_level * 1.05 if delta > 0 else self.zoom_level / 1.05
        )
        new_zoom = max(0.1, min(10.0, new_zoom))
        if abs(new_zoom - self.zoom_level) < 0.001:
            return

        old_zoom = self.zoom_level
        img_x = mouse_pos.x() - self.image_pos.x()
        img_y = mouse_pos.y() - self.image_pos.y()
        self.zoom_level = new_zoom
        self._apply_zoom(
            keep_center=mouse_pos,
            old_img_offset=(img_x, img_y),
            old_zoom=old_zoom
        )

    def paintEvent(self, _event):  # pylint: disable=invalid-name
        """绘制事件：背景 + 图像 + 选框 + 水印预览"""
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.white)

        if self.current_pixmap is not None:
            target_rect = QRect(
                self.image_pos.x(), self.image_pos.y(),
                self.current_pixmap.width(), self.current_pixmap.height()
            )
            painter.drawPixmap(target_rect, self.current_pixmap,
                               self.current_pixmap.rect())

            if self.is_selecting and self.selection_start and self.selection_end:
                pen = QPen(Qt.red, 2, Qt.DashLine)
                painter.setPen(pen)
                rect = self._get_selection_rect()
                if rect:
                    painter.drawRect(rect)

            if (self.watermark_display is not None
                    and self.watermark_mouse_pos is not None
                    and self.get_current_tool_mode() == 'watermark'):
                wm_w = self.watermark_display.width()
                wm_h = self.watermark_display.height()
                painter.drawPixmap(
                    self.watermark_mouse_pos.x(),
                    self.watermark_mouse_pos.y(), wm_w, wm_h,
                    self.watermark_display
                )
        else:
            painter.setPen(Qt.gray)
            font = QFont("Microsoft YaHei", -1)
            font.setBold(True)
            font.setPointSize(16)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignCenter, "请选择图片进行编辑")
