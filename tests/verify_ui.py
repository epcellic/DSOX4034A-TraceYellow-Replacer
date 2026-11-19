from pathlib import Path
import json
import os
import sys
import time

SCALE = sys.argv[1] if len(sys.argv) > 1 else '1.0'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QT_SCALE_FACTOR'] = SCALE
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from waveform_support import add_local_dependencies
add_local_dependencies()
import recolor_waveforms as engine
engine.prepare_codecs()
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog
from waveform_ui import Workspace, ColorWindow, configure_application
from PIL import Image
import numpy as np
from fixtures import sample_image

QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QApplication([])
app.setStyle('Fusion')
# The offscreen platform has no Windows font database; load system fonts for rendering QA.
for name in ('msyh.ttc', 'msyhbd.ttc', 'segoeui.ttf'):
    path = Path(os.environ['WINDIR']) / 'Fonts' / name
    if path.is_file():
        QFontDatabase.addApplicationFont(str(path))
configure_application(app)
QA = ROOT / '.packaging' / 'qa'
inputs = QA / 'ui_inputs'
folder = inputs / 'nested'
folder.mkdir(parents=True, exist_ok=True)
sample = sample_image()
for index in range(13):
    sample.save(inputs / f'image_{index:02}.png')
for name in ('sample.png', 'second.png', 'third.png'):
    sample.save(folder / name)
output = QA / ('gui_output_' + SCALE)
w = Workspace(engine, inputs, output)
w.resize(1180, 980)
w.show()


def wait_for(condition, timeout=20):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() >= deadline:
            raise AssertionError('Timed out waiting for Qt state: ' + w.status.text() + ' / ' + w.preview_info.text())
        QTest.qWait(20)
        # Give Python QThread workers an explicit scheduling opportunity.
        time.sleep(.01)


def drop(path, text=False):
    mime = QMimeData()
    if text:
        mime.setText('"' + str(path) + '"')
    else:
        mime.setUrls([QUrl.fromLocalFile(str(path))])
    enter = QDragEnterEvent(QPoint(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(w.drop_zone, enter)
    assert enter.isAccepted()
    event = QDropEvent(QPointF(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(w.drop_zone, event)
    assert event.isAccepted()
    wait_for(lambda: not w._scanning)


wait_for(lambda: not w._scanning and not w.preview.image.isNull())
assert w.model.rowCount() == 16 and w.start_button.isEnabled()
if SCALE == '1.0':
    w.grab().save(str(QA / '新版界面预览.png'))

# Both wide and compact layouts must keep the action row inside the window.
for width, height in ((1180, 980), (800, 620), (940, 680)):
    w.resize(width, height)
    QTest.qWait(100)
    pos = w.start_button.mapTo(w, QPoint(0, 0))
    assert pos.x() >= 0 and pos.y() >= 0
    assert pos.x() + w.start_button.width() <= w.width()
    assert pos.y() + w.start_button.height() <= w.height()
    assert w._narrow == (w.width() < 1030)
w.resize(1180, 980)

# Exercise the real picker button and modal acceptance, not just a color setter.
picker_checks = []
def choose_color():
    dialog = app.activeModalWidget()
    assert isinstance(dialog, ColorWindow)
    dialog.hex_edit.selectAll()
    QTest.keyClicks(dialog.hex_edit, '#2A62D8')
    assert dialog.selected_color.name().upper() == '#2A62D8'
    assert dialog.accept_button.isEnabled()
    assert [edit.text() for edit in dialog.rgb] == ['42', '98', '216']
    dialog.rgb[0].selectAll()
    QTest.keyClicks(dialog.rgb[0], '68')
    assert dialog.selected_color.name().upper() == '#4462D8'
    dialog.hex_edit.selectAll()
    QTest.keyClicks(dialog.hex_edit, '#2A62D8')
    if SCALE == '1.0':
        dialog.grab().save(str(QA / '新版选色窗口.png'))
    picker_checks.append(True)
    QTest.mouseClick(dialog.accept_button, Qt.MouseButton.LeftButton)

QTimer.singleShot(70, choose_color)
QTest.mouseClick(w.color_button, Qt.MouseButton.LeftButton)
assert picker_checks and w.target.name().upper() == '#2A62D8'

picture = folder / 'sample.png'
drop(folder)
assert w.model.rowCount() == 3
drop(picture)
assert w.model.rowCount() == 1
drop(folder, text=True)
assert w.model.rowCount() == 3
drop(picture, text=True)
assert w.model.rowCount() == 1
wait_for(lambda: not w.preview.image.isNull())
assert w.output_edit.text() == str(output)

# Invalid HEX values cannot start a job; valid values reach the batch engine.
w.hex_edit.setText('#12')
assert not w.start_button.isEnabled()
w.hex_edit.setText('#2A62D8')
assert w.start_button.isEnabled()
QTest.mouseClick(w.start_button, Qt.MouseButton.LeftButton)
wait_for(lambda: not w._running and w._report is not None)
assert w._report['processed'] == 1 and w._report['errors'] == 0
assert w._report['target_color'] == '#2A62D8'
assert w.open_button.isEnabled()
with Image.open(picture) as original, Image.open(output / picture.name) as changed:
    a, b = np.array(original.convert('RGB')), np.array(changed.convert('RGB'))
    core = (a[..., 0] == 206) & (a[..., 1] == 206) & (a[..., 2] == 0)
    assert core.any() and np.all(b[core] == [42, 98, 216])
    mask = engine.yellow_mask(a)
    assert np.array_equal(a[~mask], b[~mask])

w.input_edit.setText(str(QA / '不存在的输入路径'))
wait_for(lambda: not w._scanning)
assert w.model.rowCount() == 0 and not w.start_button.isEnabled()
assert w.preview.image.isNull()
w.close()
wait_for(lambda: not w._threads)
summary = {'passed': True, 'scale_factor': SCALE, 'device_pixel_ratio': app.devicePixelRatio(),
           'recursive_scan': True, 'folder_image_and_text_drop': True, 'custom_color_picker': True,
           'blue_export_verified': True, 'outside_selection_unchanged': True,
           'responsive_layouts': True, 'invalid_input_rejected': True}
(QA / ('ui_verification_' + SCALE + '.json')).write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(json.dumps(summary))
