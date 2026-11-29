from pathlib import Path
import hashlib
import json
import os
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SCALE = sys.argv[1] if len(sys.argv) > 1 else '1.0'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QT_SCALE_FACTOR'] = SCALE
from waveform_support import add_local_dependencies
add_local_dependencies()
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PIL import Image
import numpy as np
import recolor_waveforms as engine
from waveform_ui import Workspace, configure_application
from plot_fixtures import scope_image

engine.prepare_codecs()
qa = ROOT / '.packaging' / 'crop_qa'
inputs, output = qa / 'ui_inputs', qa / ('ui_output_' + SCALE)
inputs.mkdir(parents=True, exist_ok=True)
original, _ = scope_image()
original.save(inputs / '01_scope.png')
original.resize((600, 450)).save(inputs / '02_small.png')
Image.new('RGB', (400, 300), 'white').save(inputs / '99_unknown.png')
hashes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs.glob('*.png')}
app = QApplication([])
app.setStyle('Fusion')
for name in ('msyh.ttc', 'msyhbd.ttc', 'segoeui.ttf'):
    path = Path(os.environ['WINDIR']) / 'Fonts' / name
    if path.is_file():
        QFontDatabase.addApplicationFont(str(path))
configure_application(app)
w = Workspace(engine, inputs, output, operation='recolor-crop')
w.resize(1400, 980)
w.show()

def wait(condition, seconds=30):
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            raise AssertionError(w.status.text() + ' / ' + w.preview_info.text())
        QTest.qWait(20)
        time.sleep(.01)

def ready():
    wait(lambda: not w._scanning and not w._preview_timer.isActive() and not w._threads and not w._images[1].isNull())

ready()
assert w.model.rowCount() == 3 and w._crop_box is not None
assert w.crop_padding.isEnabled() and w.color_card.isEnabled()
assert w._images[1].width() < w._images[0].width()
QTest.mouseClick(w.original_tab, Qt.MouseButton.LeftButton)
assert w.preview.crop_box == w._crop_box
QTest.qWait(80)
if SCALE == '1.0':
    w.grab().save(str(qa / '新界面_识别范围.png'))
QTest.mouseClick(w.converted_tab, Qt.MouseButton.LeftButton)
assert w.preview.crop_box is None
QTest.qWait(80)
if SCALE == '1.0':
    w.grab().save(str(qa / '新界面_处理后.png'))
w.operation.setCurrentIndex(w.operation.findData('crop'))
ready()
assert not w.color_card.isEnabled()
w.hex_edit.setText('#invalid')
ready()
assert w.start_button.isEnabled()
QTest.mouseClick(w.start_button, Qt.MouseButton.LeftButton)
wait(lambda: not w._running and w._report is not None)
assert w._report['operation'] == 'crop' and w._report['cropped_frames'] == 2
assert w._report['crop_not_detected_frames'] == 1 and w._report['errors'] == 0
assert '保留整图' in w.status.text()
assert '保留整图' in w.model.states[2]
for record in w._report['images']:
    with Image.open(record['input']) as before, Image.open(record['output']) as after:
        expected, _, _ = engine.process_image(before, auto_crop=True, recolor=False)
        assert np.array_equal(np.asarray(after), np.asarray(expected))
w.operation.setCurrentIndex(w.operation.findData('recolor-crop'))
w.hex_edit.setText('#2A62D8')
w.crop_padding.setValue(3)
ready()
QTest.mouseClick(w.start_button, Qt.MouseButton.LeftButton)
wait(lambda: not w._running and w._report['operation'] == 'recolor-crop')
assert w._report['crop_padding'] == 3 and w._report['cropped_frames'] == 2
for record in w._report['images']:
    with Image.open(record['input']) as before, Image.open(record['output']) as after:
        expected, _, _ = engine.process_image(before, (42, 98, 216), auto_crop=True, crop_padding=3)
        assert np.array_equal(np.asarray(after), np.asarray(expected))
assert all(hashlib.sha256(p.read_bytes()).hexdigest() == digest for p, digest in hashes.items())
w.table.selectRow(2)
ready()
assert w._crop_box is None and '保留整图' in w.preview_info.text()
w.operation.setCurrentIndex(w.operation.findData('recolor'))
ready()
assert not w.crop_padding.isEnabled() and not w.show_crop_box.isVisible()
assert w._images[0].size() == w._images[1].size()
QTest.mouseClick(w.start_button, Qt.MouseButton.LeftButton)
wait(lambda: not w._running and w._report['operation'] == 'recolor')
assert not w.model.warnings, 'Warnings from an earlier crop job must not leak into a recolor-only job.'
for width, height in ((1400, 980), (980, 720), (800, 620)):
    w.resize(width, height)
    QTest.qWait(80)
    point = w.start_button.mapTo(w, QPoint(0, 0))
    assert 0 <= point.x() and point.x() + w.start_button.width() <= w.width()
    assert 0 <= point.y() and point.y() + w.start_button.height() <= w.height()
w.close()
wait(lambda: not w._threads)
summary = {'passed': True, 'scale': SCALE, 'original_crop_overlay': True, 'result_has_no_overlay': True,
           'all_three_processing_modes': True, 'crop_only_ignores_disabled_color': True,
           'preview_and_export_pipeline_consistent': True, 'batch_mixed_images_safe_fallback': True,
           'padding_controls_export': True, 'unknown_preview_explained': True,
           'originals_preserved': True, 'compact_layout': True}
(qa / ('ui_verification_' + SCALE + '.json')).write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(json.dumps(summary), flush=True)
