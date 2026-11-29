"""Qt 6 desktop workspace with native file dialogs, drag/drop, and live preview."""

from __future__ import annotations

from pathlib import Path
import re

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QIntValidator, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSpinBox, QTableView, QVBoxLayout, QWidget,
)

from waveform_support import APP_VERSION


STYLE = """
QMainWindow, QDialog { background: #f3f6fb; }
QWidget#Page { background: #f3f6fb; }
QWidget { font-family: 'Microsoft YaHei UI'; font-size: 10pt; color: #202b3e; }
QLabel { background: transparent; }
QLabel#Title { font-size: 23pt; font-weight: 700; color: #17243c; }
QLabel#Subtitle, QLabel#Muted { color: #718096; }
QLabel#CardTitle { font-size: 11pt; font-weight: 700; }
QLabel#Section { color: #2563eb; background: #edf3ff; border-radius: 9px; padding: 5px 8px; font-weight: 700; }
QLabel#Badge { color: #597087; background: #e9eef5; border-radius: 12px; padding: 6px 11px; font-size: 9pt; }
QLabel#Field { color: #526176; font-weight: 600; font-size: 9pt; }
QLabel#Error { color: #b8374f; font-size: 9pt; }
QFrame#Card { background: white; border: 1px solid #e4eaf3; border-radius: 14px; }
QFrame#Footer { background: white; border-top: 1px solid #e4eaf3; }
QPushButton { background: white; border: 1px solid #dce3ed; border-radius: 8px; padding: 8px 13px; min-height: 18px; }
QPushButton:hover { background: #f2f6fc; border-color: #bccde6; }
QPushButton:pressed { background: #e8effa; }
QPushButton:disabled { color: #a1adbd; background: #f7f9fc; border-color: #e7ecf3; }
QPushButton#Primary { color: white; background: #2563eb; border-color: #2563eb; font-weight: 600; padding: 10px 26px; }
QPushButton#Primary:hover { background: #1d55ce; }
QPushButton#Primary:disabled { color: #f5f8ff; background: #a7bdea; border-color: #a7bdea; }
QPushButton#Tab { border: none; background: #f1f4f9; padding: 6px 14px; border-radius: 7px; }
QPushButton#Tab:checked { background: #e7efff; color: #215bd4; font-weight: 600; }
QLineEdit, QSpinBox { background: #f9fbfe; border: 1px solid #dfe6f0; border-radius: 8px; padding: 9px 10px; selection-background-color: #d5e4ff; }
QLineEdit:focus, QSpinBox:focus { background: white; border-color: #4380f2; }
QLineEdit[invalid='true'] { border-color: #d86c7c; }
QLineEdit:disabled { color: #8996aa; background: #f4f6fa; }
QSpinBox QLineEdit { border: none; background: transparent; padding: 0px; }
QComboBox { background: #f9fbfe; border: 1px solid #dfe6f0; border-radius: 8px; padding: 9px 30px 9px 10px; min-height: 20px; }
QComboBox:focus { border-color: #4380f2; }
QComboBox::drop-down { width: 24px; border: none; }
QComboBox QAbstractItemView { background: white; selection-background-color: #e7efff; selection-color: #215bd4; }
QCheckBox { spacing: 8px; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 3px; }
QScrollBar::handle:vertical { background: #cbd4e1; border-radius: 3px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QTableView { background: white; border: none; selection-background-color: #edf3ff; selection-color: #204a9a; gridline-color: #f0f3f8; }
QTableView::item { padding: 5px 8px; border-bottom: 1px solid #f0f3f8; }
QHeaderView::section { background: #f7f9fc; border: none; border-bottom: 1px solid #e7ecf4; color: #748196; padding: 8px; text-align: left; }
QProgressBar { background: #eaf0f8; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; }
QProgressBar::chunk { background: #3c78ef; border-radius: 3px; }
QToolTip { background: #18283f; color: white; border: none; padding: 7px; }
"""


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    item = QLabel(text)
    item.setObjectName(name)
    item.setWordWrap(wrap)
    return item


def card(title: str, number: str = "") -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setObjectName("Card")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    heading = QHBoxLayout()
    if number:
        heading.addWidget(label(number, "Section"))
    heading.addWidget(label(title, "CardTitle"))
    heading.addStretch()
    layout.addLayout(heading)
    return panel, layout


def wave_icon() -> QIcon:
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2563eb"))
    painter.drawRoundedRect(QRectF(2, 2, 124, 124), 30, 30)
    painter.setPen(QPen(QColor("white"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    path = QPainterPath(QPointF(21, 83))
    for x, y in ((37, 83), (37, 44), (65, 44), (65, 83), (91, 83), (91, 44), (108, 44)):
        path.lineTo(x, y)
    painter.drawPath(path)
    painter.end()
    return QIcon(pixmap)


class SaturationValue(QWidget):
    changed = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.hue, self.saturation, self.value = 0.16, 1.0, 0.7
        self.setMinimumSize(300, 178)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 10, 10)
        p.setClipPath(clip)
        color = QLinearGradient(rect.topLeft(), rect.topRight())
        color.setColorAt(0, QColor("white"))
        color.setColorAt(1, QColor.fromHsvF(self.hue, 1, 1))
        p.fillRect(rect, color)
        shade = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor("black"))
        p.fillRect(rect, shade)
        p.setClipping(False)
        point = QPointF(rect.left() + self.saturation * rect.width(), rect.top() + (1 - self.value) * rect.height())
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 100), 4))
        p.drawEllipse(point, 6, 6)
        p.setPen(QPen(QColor("white"), 2))
        p.drawEllipse(point, 6, 6)

    def mousePressEvent(self, event):
        self._choose(event.position())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._choose(event.position())

    def _choose(self, point):
        self.saturation = min(1, max(0, point.x() / max(1, self.width() - 1)))
        self.value = 1 - min(1, max(0, point.y() / max(1, self.height() - 1)))
        self.update()
        self.changed.emit(self.saturation, self.value)


class HueStrip(QWidget):
    changed = Signal(float)

    def __init__(self):
        super().__init__()
        self.hue = 0.16
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(7, 8, self.width() - 14, 12)
        gradient = QLinearGradient(rect.topLeft(), rect.topRight())
        for index in range(7):
            gradient.setColorAt(index / 6, QColor.fromHsvF(min(index / 6, 0.99999), 1, 1))
        p.setBrush(gradient)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)
        p.setBrush(QColor.fromHsvF(self.hue, 1, 1))
        p.setPen(QPen(QColor("white"), 3))
        p.drawEllipse(QPointF(rect.left() + self.hue * rect.width(), 14), 8, 8)

    def _choose(self, event):
        self.hue = min(0.99999, max(0, (event.position().x() - 7) / max(1, self.width() - 14)))
        self.update()
        self.changed.emit(self.hue)

    def mousePressEvent(self, event):
        self._choose(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._choose(event)


class ColorWindow(QDialog):
    def __init__(self, color: QColor, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择目标颜色")
        self.setMinimumWidth(460)
        self.selected_color = QColor(color)
        self._updating = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)
        layout.addWidget(label("选择目标颜色", "CardTitle"))
        layout.addWidget(label("在色板中取色，或直接输入 HEX / RGB。", "Muted"))
        self.square = SaturationValue()
        self.strip = HueStrip()
        layout.addWidget(self.square)
        layout.addWidget(self.strip)
        row = QHBoxLayout()
        self.sample = QLabel()
        self.sample.setFixedSize(44, 44)
        row.addWidget(self.sample)
        self.hex_edit = QLineEdit()
        self.hex_edit.setAccessibleName("颜色十六进制值")
        row.addWidget(self.hex_edit)
        self.rgb = []
        for channel in "RGB":
            row.addWidget(label(channel, "Muted"))
            edit = QLineEdit()
            edit.setValidator(QIntValidator(0, 255, edit))
            edit.setMaxLength(3)
            edit.setFixedWidth(60)
            edit.setAccessibleName(channel + " 通道")
            edit.textEdited.connect(self._from_rgb)
            self.rgb.append(edit)
            row.addWidget(edit)
        layout.addLayout(row)
        swatches = QHBoxLayout()
        for value in ("#A8A209", "#2563EB", "#12966F", "#D5772C", "#8457C2", "#C9435F", "#343F52"):
            button = QPushButton()
            button.setFixedSize(30, 30)
            button.setToolTip(value)
            button.setAccessibleName(value)
            button.setStyleSheet(f"QPushButton {{ background:{value}; border:1px solid #d8dfea; border-radius:14px; padding:0; min-width:28px; max-width:28px; min-height:28px; max-height:28px; }}")
            button.clicked.connect(lambda checked=False, v=value: self._set_color(QColor(v)))
            swatches.addWidget(button)
        swatches.addStretch()
        layout.addLayout(swatches)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.accept_button = QPushButton("使用此颜色")
        self.accept_button.setObjectName("Primary")
        self.accept_button.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.accept_button)
        layout.addLayout(buttons)
        self.square.changed.connect(self._from_sv)
        self.strip.changed.connect(self._from_hue)
        self.hex_edit.textEdited.connect(self._from_hex)
        self._set_color(color)

    def _set_color(self, color):
        if not color.isValid():
            return
        self._updating = True
        self.selected_color = QColor(color)
        h, s, v, _ = color.getHsvF()
        if h >= 0:
            self.square.hue = self.strip.hue = h
        self.square.saturation, self.square.value = s, v
        self.square.update()
        self.strip.update()
        self.hex_edit.setText(color.name().upper())
        for edit, value in zip(self.rgb, (color.red(), color.green(), color.blue())):
            edit.setText(str(value))
        self.sample.setStyleSheet(f"background:{color.name()}; border:1px solid #d8dfea; border-radius:10px;")
        self.accept_button.setEnabled(True)
        self._updating = False

    def _from_sv(self, saturation, value):
        self._set_color(QColor.fromHsvF(self.square.hue, saturation, value))

    def _from_hue(self, hue):
        self._set_color(QColor.fromHsvF(hue, self.square.saturation, self.square.value))

    def _from_rgb(self, text=""):
        if not self._updating:
            valid = all(edit.hasAcceptableInput() and edit.text() for edit in self.rgb)
            self.accept_button.setEnabled(bool(valid))
            if valid:
                self._set_color(QColor(*(int(edit.text()) for edit in self.rgb)))

    def _from_hex(self, text):
        valid = re.fullmatch(r"#?[0-9a-fA-F]{6}", text.strip())
        self.accept_button.setEnabled(bool(valid))
        if valid:
            self._set_color(QColor("#" + text.strip().lstrip("#")))


class DropZone(QFrame):
    path_dropped = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setMinimumHeight(98)
        self.setObjectName("DropZone")
        self.setAccessibleName("拖入文件夹或单张图片")
        self._active = False
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        title = label("拖入文件夹或单张图片")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(title)
        hint = label("也支持从资源管理器复制的文件路径", "Muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(hint)

    @staticmethod
    def mime_path(mime) -> str:
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    return url.toLocalFile()
        if mime.hasText():
            lines = mime.text().strip().splitlines()
            if not lines:
                return ""
            text = lines[0].strip().strip('"')
            return QUrl(text).toLocalFile() if text.startswith("file:") else text
        return ""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#edf4ff" if self._active else "#f8faff"))
        p.setPen(QPen(QColor("#4f85eb" if self._active else "#c8d6ed"), 1.2, Qt.PenStyle.DashLine))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)

    def dragEnterEvent(self, event):
        if self.isEnabled() and self.mime_path(event.mimeData()):
            self._active = True
            self.update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._active = False
        self.update()

    def dropEvent(self, event):
        self._active = False
        self.update()
        path = self.mime_path(event.mimeData())
        if path:
            self.path_dropped.emit(path)
            event.acceptProposedAction()


class ImagePreview(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.crop_box = None
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_image(self, image, crop_box=None):
        self.image = image
        self.crop_box = crop_box
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor("#f7f9fc"))
        p.setPen(QPen(QColor("#edf0f6"), 1))
        p.drawRoundedRect(rect, 10, 10)
        if self.image.isNull():
            p.setPen(QColor("#8a98ad"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "选择输入图片后\n在这里预览替换效果")
            return
        available = self.size() - QSize(22, 22)
        size = self.image.size().scaled(available, Qt.AspectRatioMode.KeepAspectRatio)
        area = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(area, self.image)
        if self.crop_box is not None:
            left, top, right, bottom = self.crop_box
            selected = QRectF(area.x() + left * area.width(), area.y() + top * area.height(),
                              (right - left) * area.width(), (bottom - top) * area.height())
            outside = QPainterPath()
            outside.addRect(area)
            inside = QPainterPath()
            inside.addRect(selected)
            p.fillPath(outside.subtracted(inside), QColor(18, 31, 49, 105))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor('#22bb91'), 2))
            p.drawRect(selected)


class FileModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.files, self.relative, self.states, self.errors, self.lookup = [], [], {}, {}, {}
        self.warnings = {}

    def set_files(self, files, source):
        self.beginResetModel()
        self.files = files
        base = source if source.is_dir() else source.parent
        self.relative = [str(path.relative_to(base)) for path in files]
        self.lookup = {str(path): index for index, path in enumerate(files)}
        self.states, self.errors = {}, {}
        self.warnings = {}
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.files)

    def columnCount(self, parent=QModelIndex()):
        return 3

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("图片 / 相对路径", "格式", "处理状态")[section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return (self.relative[row], self.files[row].suffix.lstrip(".").upper(), self.states.get(row, "待处理"))[column]
        if role == Qt.ItemDataRole.ToolTipRole:
            return self.errors.get(row) or self.warnings.get(row) or str(self.files[row])
        if role == Qt.ItemDataRole.ForegroundRole and column == 2:
            return QColor('#ba3e56' if row in self.errors else '#ad7426' if row in self.warnings else '#218264' if row in self.states else '#7a899e')

    def update_record(self, path, record):
        row = self.lookup.get(str(path))
        if row is None:
            return
        self.errors.pop(row, None)
        self.warnings.pop(row, None)
        if "error" in record:
            self.states[row], self.errors[row] = "失败", record["error"]
        elif record.get("cancelled"):
            self.states[row] = "已停止"
        else:
            crops = record.get('crop_frames', [])
            if any(not frame['detected'] for frame in crops):
                self.states[row] = '已导出 · 保留整图'
                self.warnings[row] = '\n'.join(f"第 {frame['frame']} 帧：{frame['reason']}"
                                                for frame in crops if not frame['detected'])
            elif any(frame['applied'] for frame in crops):
                self.states[row] = '已换色并裁剪' if record.get('recolor_enabled') else '已裁剪'
            elif crops:
                self.states[row] = '已是完整波形框'
            else:
                self.states[row] = "已替换" if record.get("selected_pixels") else "未检出黄色"
        self.dataChanged.emit(self.index(row, 0), self.index(row, 2))


class ScanThread(QThread):
    result = Signal(int, object)
    failure = Signal(int, str)

    def __init__(self, engine, token, source, output):
        super().__init__()
        self.engine, self.token, self.source, self.output = engine, token, source, output

    def run(self):
        try:
            files = self.engine.collect_images(self.source, self.output)
            self.result.emit(self.token, files)
        except Exception as exc:
            self.failure.emit(self.token, str(exc))


class PreviewThread(QThread):
    result = Signal(int, object, object, str, object)
    failure = Signal(int, str)

    def __init__(self, engine, token, path, target, *, auto_crop=False, recolor=True, crop_padding=0):
        super().__init__()
        self.engine, self.token, self.path, self.target = engine, token, path, target
        self.options = dict(auto_crop=auto_crop, recolor=recolor, crop_padding=crop_padding)

    @staticmethod
    def qt_image(image):
        image = image.convert("RGBA")
        image.thumbnail((1200, 900))
        return QImage(image.tobytes(), image.width, image.height, image.width * 4, QImage.Format.Format_RGBA8888).copy()

    def run(self):
        try:
            with self.engine.Image.open(self.path) as opened:
                original = self.engine.ImageOps.exif_transpose(opened)
                converted, stats, crop = self.engine.process_image(original, self.target, **self.options)
                note = f'{original.width} × {original.height}'
                if crop is not None:
                    if crop['detected']:
                        note += f" → {converted.width} × {converted.height} · 已识别波形框"
                    else:
                        note += ' · 未识别到波形框，保留整图'
                if self.options['recolor']:
                    note += ' · ' + ('已识别黄色波形及标注' if stats['selected_pixels'] else '未检出黄色')
                if getattr(opened, 'n_frames', 1) > 1:
                    note += ' · 预览首帧，导出处理全部帧'
                normalized_box = None
                if crop and crop['box']:
                    x0, y0, x1, y1 = crop['box']
                    normalized_box = (x0 / original.width, y0 / original.height,
                                      x1 / original.width, y1 / original.height)
                self.result.emit(self.token, self.qt_image(original), self.qt_image(converted), note, normalized_box)
        except Exception as exc:
            self.failure.emit(self.token, str(exc))


class BatchThread(QThread):
    progress = Signal(int, int, object, object)
    result = Signal(object)
    failure = Signal(str)

    def __init__(self, engine, source, output, target, **options):
        super().__init__()
        self.engine, self.source, self.output, self.target = engine, source, output, target
        self.options = options

    def run(self):
        try:
            self.result.emit(self.engine.run_batch(
                self.source, self.output, self.target,
                progress=self.progress.emit, should_cancel=self.isInterruptionRequested,
                **self.options,
            ))
        except Exception as exc:
            self.failure.emit(str(exc))


class Workspace(QMainWindow):
    def __init__(self, engine, source: Path, output: Path | None = None, color="#A8A209", *, operation='recolor', crop_padding=0):
        super().__init__()
        self.engine = engine
        self.target = QColor(color)
        self._threads, self._scan_token, self._preview_token = [], 0, 0
        self._scanning, self._running, self._closing = False, False, False
        self._output_manual = output is not None
        self._report, self._preview_path, self._images = None, None, (QImage(), QImage())
        self._crop_box = None
        self.setWindowTitle(f"示波器黄色替换 {APP_VERSION} · 波形颜色工作台")
        self.setWindowIcon(wave_icon())
        screen = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(760, max(320, screen.width() - 32)), min(520, max(320, screen.height() - 32)))
        self.resize(min(1180, screen.width() - 48), min(880, screen.height() - 48))
        self.setStyleSheet(STYLE)
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        root.addWidget(self.scroll, 1)
        page = QWidget()
        page.setObjectName("Page")
        content = QVBoxLayout(page)
        content.setContentsMargins(28, 24, 28, 22)
        content.setSpacing(18)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(wave_icon().pixmap(46, 46))
        header.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        titles.addWidget(label("示波器黄色替换", "Title"))
        titles.addWidget(label("黄色替换 · 自动识别波形框 · 批量裁剪导出", "Subtitle"))
        header.addLayout(titles)
        header.addStretch()
        header.addWidget(label("仪器截图专用", "Badge"))
        content.addLayout(header)
        self.grid = QGridLayout()
        self.grid.setSpacing(18)
        content.addLayout(self.grid)
        self.settings = QWidget()
        settings = QVBoxLayout(self.settings)
        settings.setContentsMargins(0, 0, 0, 0)
        settings.setSpacing(14)
        input_card, box = card("输入图片", "01")
        box.addWidget(label("文件夹或单张图片", "Field"))
        self.input_edit = QLineEdit(str(source))
        self.input_edit.setAccessibleName("输入路径")
        self.input_edit.setPlaceholderText("粘贴路径，或拖入下方区域")
        box.addWidget(self.input_edit)
        browse = QHBoxLayout()
        self.folder_button = QPushButton("选择文件夹")
        self.file_button = QPushButton("选择单张图片")
        browse.addWidget(self.folder_button)
        browse.addWidget(self.file_button)
        browse.addStretch()
        self.scan_hint = label("自动扫描所有子文件夹", "Muted")
        box.addLayout(browse)
        box.addWidget(self.scan_hint)
        self.drop_zone = DropZone()
        box.addWidget(self.drop_zone)
        settings.addWidget(input_card)
        output_card, box = card("输出位置", "02")
        row = QHBoxLayout()
        self.output_edit = QLineEdit(str(output) if output else "")
        self.output_edit.setAccessibleName("输出路径")
        self.output_button = QPushButton("选择位置")
        row.addWidget(self.output_edit, 1)
        row.addWidget(self.output_button)
        box.addLayout(row)
        box.addWidget(label("输出无损 PNG，保留子文件夹结构和原图。", "Muted", True))
        settings.addWidget(output_card)
        process_card, box = card('处理方式', '03')
        self.operation = QComboBox()
        self.operation.setAccessibleName('处理方式')
        self.operation.addItem('仅替换黄色 · 保持完整截图', 'recolor')
        self.operation.addItem('替换黄色并自动裁剪波形框', 'recolor-crop')
        self.operation.addItem('仅自动裁剪波形框 · 保持原色', 'crop')
        self.operation.setCurrentIndex(max(0, self.operation.findData(operation)))
        box.addWidget(self.operation)
        padding_row = QHBoxLayout()
        padding_row.addWidget(label('裁剪留边', 'Field'))
        self.crop_padding = QSpinBox()
        self.crop_padding.setAccessibleName('裁剪留边')
        self.crop_padding.setRange(0, 64)
        self.crop_padding.setSuffix(' px')
        self.crop_padding.setValue(crop_padding)
        self.crop_padding.setMaximumWidth(115)
        self.crop_padding.setToolTip('按原图像素，在识别出的绘图区四周增加留边。0 表示保留网格框及框内刻度。')
        padding_row.addWidget(self.crop_padding)
        padding_row.addStretch()
        box.addLayout(padding_row)
        box.addWidget(label('自动排除顶部状态栏和右侧菜单；未识别时保留整图，并记录提示。', 'Muted', True))
        settings.addWidget(process_card)
        self.color_card, box = card("目标颜色", "04")
        row = QHBoxLayout()
        self.swatch = QPushButton()
        self.swatch.setAccessibleName("打开目标颜色选色窗口")
        self.swatch.setFixedSize(58, 58)
        row.addWidget(self.swatch)
        value = QVBoxLayout()
        value.setSpacing(5)
        value.addWidget(label("目标色 · HEX", "Field"))
        self.hex_edit = QLineEdit(self.target.name().upper())
        self.hex_edit.setAccessibleName("目标颜色 HEX")
        self.hex_edit.setMaximumWidth(145)
        value.addWidget(self.hex_edit)
        row.addLayout(value)
        row.addStretch()
        self.color_button = QPushButton("选择颜色…")
        row.addWidget(self.color_button)
        box.addLayout(row)
        self.color_error = label("", "Error")
        self.color_error.hide()
        box.addWidget(self.color_error)
        box.addWidget(label("识别原色固定为示波器黄色，同时替换波形和同色标注。", "Muted", True))
        settings.addWidget(self.color_card)
        self.preview_card, box = card("效果预览")
        tabs = QHBoxLayout()
        group = QButtonGroup(self)
        self.original_tab, self.converted_tab = QPushButton("原图 / 裁剪范围"), QPushButton("处理后")
        for index, button in enumerate((self.original_tab, self.converted_tab)):
            button.setObjectName("Tab")
            button.setCheckable(True)
            group.addButton(button, index)
            tabs.addWidget(button)
        self.converted_tab.setChecked(True)
        group.idClicked.connect(self._show_preview)
        tabs.addStretch()
        box.addLayout(tabs)
        self.preview = ImagePreview()
        box.addWidget(self.preview, 1)
        self.preview_name = label("尚未选择图片", "Field", True)
        self.preview_info = label("选中下方扫描列表中的图片，即可切换预览。", "Muted", True)
        box.addWidget(self.preview_name)
        box.addWidget(self.preview_info)
        self.show_crop_box = QCheckBox('原图显示识别范围')
        self.show_crop_box.setChecked(True)
        self.show_crop_box.setToolTip('绿色框为导出范围，暗色区域将裁掉。处理后预览不包含这些辅助线。')
        box.addWidget(self.show_crop_box)
        self.grid.addWidget(self.settings, 0, 0)
        self.grid.addWidget(self.preview_card, 0, 1)
        self._narrow = None
        files_card, box = card("扫描结果")
        self.file_count = label("正在扫描…", "Muted")
        box.addWidget(self.file_count)
        self.model = FileModel()
        self.table = QTableView()
        self.table.setAccessibleName("扫描图片列表")
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 90)
        self.table.setColumnWidth(2, 180)
        self.table.setMinimumHeight(188)
        self.table.setMaximumHeight(260)
        box.addWidget(self.table)
        content.addWidget(files_card)
        self.scroll.setWidget(page)
        footer = QFrame()
        footer.setObjectName("Footer")
        bottom = QHBoxLayout(footer)
        bottom.setContentsMargins(28, 16, 28, 16)
        information = QVBoxLayout()
        information.setSpacing(9)
        self.status = label("选择输入位置后，点击“开始替换”。", "Muted")
        self.status.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        information.addWidget(self.status)
        information.addWidget(self.progress)
        bottom.addLayout(information, 1)
        self.open_button = QPushButton("打开结果")
        self.open_button.setEnabled(False)
        self.cancel_button = QPushButton("停止")
        self.cancel_button.hide()
        self.start_button = QPushButton("开始替换")
        self.start_button.setObjectName("Primary")
        self.start_button.setMinimumWidth(144)
        bottom.addWidget(self.open_button)
        bottom.addWidget(self.cancel_button)
        bottom.addWidget(self.start_button)
        root.addWidget(footer)
        self._scan_timer = QTimer(self)
        self._scan_timer.setSingleShot(True)
        self._scan_timer.timeout.connect(self.scan)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self.request_preview)
        self.input_edit.textChanged.connect(self._input_changed)
        self.output_edit.textEdited.connect(self._output_changed)
        self.folder_button.clicked.connect(self.choose_folder)
        self.file_button.clicked.connect(self.choose_file)
        self.output_button.clicked.connect(self.choose_output)
        self.drop_zone.path_dropped.connect(self.set_input)
        self.swatch.clicked.connect(self.choose_color)
        self.color_button.clicked.connect(self.choose_color)
        self.hex_edit.textChanged.connect(self._color_changed)
        self.hex_edit.editingFinished.connect(self._normalize_color)
        self.start_button.clicked.connect(self.start_batch)
        self.cancel_button.clicked.connect(self.stop_batch)
        self.open_button.clicked.connect(self.open_output)
        self.table.selectionModel().currentRowChanged.connect(self._selection_changed)
        self.operation.currentIndexChanged.connect(self._processing_changed)
        self.crop_padding.valueChanged.connect(self._processing_changed)
        self.show_crop_box.toggled.connect(lambda: self._show_preview(0 if self.original_tab.isChecked() else 1))
        self._update_swatch()
        self._input_changed()
        self._processing_changed()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "grid"):
            return
        narrow = self.width() < 1030
        if narrow != self._narrow:
            self.grid.removeWidget(self.settings)
            self.grid.removeWidget(self.preview_card)
            self.grid.addWidget(self.settings, 0, 0)
            self.grid.addWidget(self.preview_card, 1 if narrow else 0, 0 if narrow else 1)
            self.grid.setColumnStretch(0, 2)
            self.grid.setColumnStretch(1, 0 if narrow else 3)
            self._narrow = narrow

    def _track(self, worker):
        self._threads.append(worker)
        worker.finished.connect(lambda w=worker: self._thread_finished(w))
        worker.start()

    def _thread_finished(self, worker):
        if worker in self._threads:
            self._threads.remove(worker)
        worker.deleteLater()
        if self._closing and not self._threads:
            QTimer.singleShot(0, self.close)

    def _source(self):
        return Path(self.input_edit.text().strip().strip('"')).expanduser().resolve()

    def _output(self):
        return Path(self.output_edit.text().strip().strip('"')).expanduser().resolve()

    def set_input(self, path):
        if not self._running:
            self.input_edit.setText(path)

    def _input_changed(self):
        self._scan_token += 1
        self._preview_token += 1
        self._scanning = True
        self._preview_path = None
        self._images = (QImage(), QImage())
        self._crop_box = None
        self.preview.set_image(QImage())
        self.preview_name.setText("尚未选择图片")
        self.preview_info.setText("选中扫描列表中的图片，即可切换预览。")
        self.model.set_files([], Path("."))
        self._report = None
        self.open_button.setEnabled(False)
        text = self.input_edit.text().strip().strip('"')
        if text and not self._output_manual:
            source = Path(text).expanduser()
            base = source if source.is_dir() or not source.suffix else source.parent
            self.output_edit.setText(str(base / self.engine.DEFAULT_OUTPUT_NAME))
        self.file_count.setText("正在扫描输入位置…")
        self._scan_timer.start(350)
        self._update_actions()

    def _output_changed(self):
        self._output_manual = True
        self._report = None
        self.open_button.setEnabled(False)
        self._scan_token += 1
        self._scanning = True
        self._scan_timer.start(350)
        self._update_actions()

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "选择输入图片文件夹", self.input_edit.text())
        if path:
            self.set_input(path)

    def choose_file(self):
        extensions = " ".join("*" + suffix for suffix in sorted(self.engine.IMAGE_SUFFIXES))
        path, _ = QFileDialog.getOpenFileName(self, "选择单张示波器图片", self.input_edit.text(), f"图片 ({extensions});;所有文件 (*)")
        if path:
            self.set_input(path)

    def choose_output(self):
        path = QFileDialog.getExistingDirectory(self, "选择输出文件夹", self.output_edit.text())
        if path:
            self.output_edit.setText(path)
            self._output_changed()

    def scan(self):
        if self._running or self._closing:
            return
        if not self.input_edit.text().strip() or not self.output_edit.text().strip():
            self._scan_failed(self._scan_token, "请填写输入和输出路径。")
            return
        try:
            source, output = self._source(), self._output()
            if source == output or (source.is_dir() and source.is_relative_to(output)):
                raise ValueError("输出位置需要与原图分开，请选择子文件夹或其他文件夹。")
            worker = ScanThread(self.engine, self._scan_token, source, output)
            worker.result.connect(self._scan_ready)
            worker.failure.connect(self._scan_failed)
            self._track(worker)
        except (OSError, ValueError) as exc:
            self._scan_failed(self._scan_token, str(exc))

    def _scan_ready(self, token, files):
        if token != self._scan_token:
            return
        self._scanning = False
        self.model.set_files(files, self._source())
        self.file_count.setText(f"共 {len(files)} 张图片 · 包含子文件夹 · 自动跳过输出目录")
        self.status.setText(f"已就绪，等待处理 {len(files)} 张图片。" if files else "未找到图片，请重新选择输入位置。")
        self.progress.setValue(0)
        self._update_actions()
        if files:
            self.table.selectRow(0)
        else:
            self._images = (QImage(), QImage())
            self.preview.set_image(QImage())
            self.preview_name.setText("尚未选择图片")

    def _scan_failed(self, token, error):
        if token != self._scan_token:
            return
        self._scanning = False
        self.model.set_files([], Path("."))
        self.file_count.setText(error)
        self.status.setText("请检查输入和输出路径。")
        self._update_actions()

    def choose_color(self):
        dialog = ColorWindow(self.target, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.hex_edit.setText(dialog.selected_color.name().upper())

    def _update_swatch(self):
        self.swatch.setStyleSheet(f"background:{self.target.name()}; border:1px solid #d2d9e5; border-radius:12px; padding:0;")
        self.swatch.setToolTip(self.target.name().upper())

    def _color_changed(self, text):
        valid = bool(re.fullmatch(r"#?[0-9a-fA-F]{6}", text.strip()))
        self.hex_edit.setProperty("invalid", not valid)
        self.hex_edit.style().unpolish(self.hex_edit)
        self.hex_edit.style().polish(self.hex_edit)
        self.color_error.setText("颜色格式为 #RRGGBB，例如 #A8A209。" if not valid else "")
        self.color_error.setVisible(not valid)
        if valid:
            self.target = QColor("#" + text.strip().lstrip("#"))
            self._update_swatch()
            self._preview_timer.start(180)
        self._update_actions()

    def _normalize_color(self):
        if re.fullmatch(r"#?[0-9a-fA-F]{6}", self.hex_edit.text().strip()):
            value = self.target.name().upper()
            if self.hex_edit.text() != value:
                self.hex_edit.setText(value)

    def _selection_changed(self, current, previous):
        if current.isValid():
            self._preview_token += 1
            self._crop_box = None
            self._preview_path = self.model.files[current.row()]
            self._preview_timer.start(100)

    def processing_options(self):
        mode = self.operation.currentData()
        return dict(auto_crop=mode != 'recolor', recolor=mode != 'crop', crop_padding=self.crop_padding.value())

    def _processing_changed(self):
        options = self.processing_options()
        self.crop_padding.setEnabled(options['auto_crop'] and not self._running)
        self.color_card.setEnabled(options['recolor'] and not self._running)
        self.show_crop_box.setVisible(options['auto_crop'])
        self._preview_token += 1
        self._crop_box = None
        self._show_preview(0 if self.original_tab.isChecked() else 1)
        self._preview_timer.start(120)
        self._update_actions()

    def request_preview(self):
        if self._preview_path is None or self._closing:
            return
        self._preview_token += 1
        worker = PreviewThread(self.engine, self._preview_token, self._preview_path,
                               (self.target.red(), self.target.green(), self.target.blue()), **self.processing_options())
        self.preview_name.setText(self._preview_path.name)
        self.preview_info.setText("正在生成预览…")
        worker.result.connect(self._preview_ready)
        worker.failure.connect(self._preview_failed)
        self._track(worker)

    def _preview_ready(self, token, original, converted, note, crop_box):
        if token == self._preview_token:
            self._images = (original, converted)
            self._crop_box = crop_box
            self.preview_info.setText(note)
            self._show_preview(0 if self.original_tab.isChecked() else 1)

    def _preview_failed(self, token, error):
        if token == self._preview_token:
            self.preview_info.setText("无法预览：" + error)
            self._images = (QImage(), QImage())
            self._crop_box = None
            self.preview.set_image(QImage())

    def _show_preview(self, index):
        self.preview.set_image(self._images[index], self._crop_box if index == 0 and self.show_crop_box.isChecked() else None)

    def _update_actions(self):
        valid = self.operation.currentData() == 'crop' or bool(re.fullmatch(r"#?[0-9a-fA-F]{6}", self.hex_edit.text().strip()))
        self.start_button.setEnabled(not self._running and not self._scanning and self.model.rowCount() > 0 and valid)
        names = {'recolor': '开始替换', 'recolor-crop': '开始换色并裁剪', 'crop': '开始裁剪'}
        self.start_button.setText('正在处理…' if self._running else names[self.operation.currentData()])

    def _set_running(self, running):
        self._running = running
        for item in (self.input_edit, self.output_edit, self.folder_button, self.file_button, self.output_button,
                     self.drop_zone, self.hex_edit, self.swatch, self.color_button, self.operation):
            item.setEnabled(not running)
        self.crop_padding.setEnabled(not running and self.processing_options()['auto_crop'])
        self.color_card.setEnabled(not running and self.processing_options()['recolor'])
        self.cancel_button.setVisible(running)
        self.cancel_button.setEnabled(running)
        self.start_button.setText("正在替换…" if running else "开始替换")
        self._update_actions()

    def start_batch(self):
        if self._running or self._scanning or not self.model.files:
            return
        self._set_running(True)
        self.open_button.setEnabled(False)
        self.status.setText("正在准备导出…")
        self.batch = BatchThread(self.engine, self._source(), self._output(),
                                  (self.target.red(), self.target.green(), self.target.blue()), **self.processing_options())
        self.batch.progress.connect(self._batch_progress)
        self.batch.result.connect(self._batch_ready)
        self.batch.failure.connect(self._batch_failed)
        self._track(self.batch)

    def stop_batch(self):
        if self._running:
            self.batch.requestInterruption()
            self.cancel_button.setEnabled(False)
            self.status.setText("正在停止，已导出的结果会保留。")

    def _batch_progress(self, index, total, path, record):
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(index)
        self.status.setText(f"正在处理 {index} / {total}" + (f" · {path.name}" if path else ""))
        if path is not None:
            self.model.update_record(path, record)

    def _batch_ready(self, report):
        self._report = report
        self._set_running(False)
        self.open_button.setEnabled(True)
        prefix = "已停止" if report["cancelled"] else "处理完成"
        detail = f"{prefix} · 成功 {report['processed']} 张 · 失败 {report['errors']} 张"
        if report['recolor_enabled']:
            detail += f" · 换色 {report['images_with_yellow']} 张"
        if report['auto_crop']:
            detail += f" · 裁剪 {report['cropped_frames']} 帧"
            if report['crop_not_detected_frames']:
                detail += f" · {report['crop_not_detected_frames']} 帧未识别，保留整图"
        self.status.setText(detail)
        if report["errors"] and not self._closing:
            message = QMessageBox(self)
            message.setIcon(QMessageBox.Icon.Warning)
            message.setWindowTitle("部分图片处理失败")
            message.setText(f"{report['errors']} 张图片未能处理，其他图片已继续导出。")
            message.setInformativeText("可在列表中查看失败项，或打开输出目录中的“处理报告.json”。")
            message.setDetailedText("\n".join(f"{Path(record['input']).name}: {record['error']}" for record in report['images'] if 'error' in record))
            message.exec()

    def _batch_failed(self, error):
        self._set_running(False)
        self.status.setText("处理未完成，请检查路径或文件权限。")
        if not self._closing:
            QMessageBox.warning(self, "无法开始处理", error)

    def open_output(self):
        path = Path(self._report["output_dir"]) if self._report else self._output()
        if path.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def closeEvent(self, event):
        active = [thread for thread in self._threads if thread.isRunning()]
        if active:
            self._closing = True
            self._scan_timer.stop()
            self._preview_timer.stop()
            for thread in active:
                thread.requestInterruption()
            self.setEnabled(False)
            self.status.setText("正在结束当前操作…")
            event.ignore()
        else:
            event.accept()


def run_window(engine, source, output, color="#A8A209", *, operation='recolor', crop_padding=0):
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setApplicationName("示波器黄色替换")
    app.setApplicationVersion(APP_VERSION)
    configure_application(app)
    app.setWindowIcon(wave_icon())
    window = Workspace(engine, source, output, color, operation=operation, crop_padding=crop_padding)
    window.show()
    return app.exec()


def configure_application(app):
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    palette = app.palette()
    for role, color in (
        (QPalette.ColorRole.Window, "#f3f6fb"),
        (QPalette.ColorRole.WindowText, "#202b3e"),
        (QPalette.ColorRole.Base, "#ffffff"),
        (QPalette.ColorRole.Text, "#202b3e"),
        (QPalette.ColorRole.Button, "#ffffff"),
        (QPalette.ColorRole.ButtonText, "#202b3e"),
        (QPalette.ColorRole.Highlight, "#2563eb"),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
