from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from waveform_support import add_local_dependencies, APP_VERSION, EXE_NAME
add_local_dependencies()
from plot_fixtures import scope_image
import recolor_waveforms as engine
from PIL import Image
import numpy as np

qa = ROOT / '.packaging' / 'crop_qa' / 'portable'
inputs = qa / '输入图片'
nested = inputs / '子文件夹'
nested.mkdir(parents=True, exist_ok=True)
image, _ = scope_image()
image.save(inputs / '01_scope.png')
image.resize((600, 450)).save(nested / '02_small.jpg', quality=80)
Image.new('RGB', (400, 300), 'white').save(inputs / '03_unknown.png')
image.save(inputs / '04_frames.tiff', save_all=True, append_images=[image.resize((600, 450))])
hashes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs.rglob('*') if p.is_file()}
environment = dict(os.environ)
for name in list(environment):
    if name.upper() in {'PYTHONPATH', 'PYTHONHOME', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH',
                        'QT_QPA_PLATFORM', 'QT_SCALE_FACTOR', 'QT_FONT_DPI'}:
        environment.pop(name)
environment['PYTHONNOUSERSITE'] = '1'
environment['PATH'] = str(Path(environment['SYSTEMROOT']) / 'System32')
moved = qa / '移动后的程序'
moved.mkdir(exist_ok=True)
exe = moved / EXE_NAME
shutil.copy2(ROOT / EXE_NAME, exe)
unrelated = qa / '无关工作目录'
unrelated.mkdir(exist_ok=True)
diagnostics = qa / 'environment.json'
result = subprocess.run([str(exe), '--self-check', '--diagnostics', str(diagnostics)], cwd=unrelated,
                        env=environment, timeout=60)
assert result.returncode == 0
data = json.loads(diagnostics.read_text(encoding='utf-8'))
assert data['frozen'] and data['version'] == APP_VERSION and data['qt_version'] == '6.12.0'
assert all('_MEI' in value for value in data['module_paths'].values())
for mode in ('crop', 'recolor-crop'):
    output = qa / mode
    result = subprocess.run([str(exe), str(inputs), '--output-dir', str(output), '--mode', mode,
                             '--color', '#2A62D8', '--crop-padding', '2', '--headless'],
                            cwd=unrelated, env=environment, timeout=90)
    assert result.returncode == 0
    report = json.loads((output / '处理报告.json').read_text(encoding='utf-8'))
    assert report['processed'] == 4 and report['errors'] == 0 and report['output_files'] == 5
    assert report['cropped_frames'] == 4 and report['crop_not_detected_frames'] == 1
    for record in report['images']:
        with Image.open(record['input']) as original:
            for frame_index, output_path in enumerate(record['outputs']):
                original.seek(frame_index)
                frame = engine.ImageOps.exif_transpose(original)
                expected, _, crop_info = engine.process_image(frame, (42, 98, 216), auto_crop=True,
                    recolor=mode != 'crop', crop_padding=2)
                assert record['crop_frames'][frame_index]['box'] == crop_info['box']
                with Image.open(output_path) as actual:
                    assert np.array_equal(np.asarray(actual), np.asarray(expected)), output_path
assert all(hashlib.sha256(p.read_bytes()).hexdigest() == digest for p, digest in hashes.items())
summary = {'passed': True, 'version': APP_VERSION, 'frozen_self_check': True,
           'python_environment_removed': True, 'moved_chinese_path_and_unrelated_cwd': True,
           'crop_and_recolor_crop_cli': True, 'multi_frame_and_recursive': True,
           'unknown_image_keeps_full_size': True, 'all_outputs_match_source': True,
           'originals_unchanged': True, 'verified_output_frames': 10,
           'exe_sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}
(qa.parent / 'exe_verification.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(json.dumps(summary), flush=True)
