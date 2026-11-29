from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import recolor_waveforms as engine
from PIL import Image
import numpy as np
from fixtures import sample_image
from waveform_support import EXE_NAME, APP_VERSION

CHECKS = ROOT / '.packaging' / 'qa'
INPUTS = CHECKS / '移动程序测试'
INPUTS.mkdir(parents=True, exist_ok=True)
engine.prepare_codecs()
picture = sample_image()

formats = {
    'PNG': 'png', 'JPEG': 'jpg', 'BMP': 'bmp', 'DIB': 'dib',
    'GIF': 'gif', 'TIFF': 'tiff', 'WEBP': 'webp', 'AVIF': 'avif',
    'HEIF': 'heic', 'JPEG2000': 'jp2', 'TGA': 'tga', 'PCX': 'pcx', 'PPM': 'ppm',
}
for format_name, extension in formats.items():
    path = INPUTS / ('截图.' + extension)
    options = {'quality': 95} if format_name in {'JPEG', 'AVIF', 'HEIF'} else {}
    if format_name == 'WEBP':
        options.update(lossless=True)
    picture.save(path, format=format_name, **options)

shutil.copyfile(INPUTS / '截图.jpg', INPUTS / '大写扩展名.JPEG')
shutil.copyfile(INPUTS / '截图.jpg', INPUTS / '截图.jfif')
shutil.copyfile(INPUTS / '截图.heic', INPUTS / '截图.heif')
nested = INPUTS / '子文件夹'
nested.mkdir(exist_ok=True)
picture.save(nested / '递归测试.png')
second = picture.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
picture.save(INPUTS / '动画.gif', save_all=True, append_images=[second], duration=100, loop=0, disposal=2)
picture.save(INPUTS / '动画.apng', format='PNG', save_all=True, append_images=[second], duration=100, loop=0)
picture.save(INPUTS / '动画.webp', save_all=True, append_images=[second], duration=100, loop=0, lossless=True)
picture.save(INPUTS / '多页.tiff', save_all=True, append_images=[second])
Image.new('RGBA', (32, 32), (180, 180, 180, 73)).save(INPUTS / '无黄色.png')
(INPUTS / '损坏.jpg').write_bytes(b'not a JPEG image')
out = INPUTS / engine.DEFAULT_OUTPUT_NAME
files = engine.collect_images(INPUTS, out)
hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}

exe = ROOT / EXE_NAME
if '--exe' in sys.argv:
    moved_exe = INPUTS / exe.name
    shutil.copyfile(exe, moved_exe)
    working_dir = CHECKS / '无关工作目录'
    working_dir.mkdir(exist_ok=True)
    environment = os.environ.copy()
    environment.pop('PYTHONPATH', None)
    environment.pop('PYTHONHOME', None)
    environment['PYTHONNOUSERSITE'] = '1'
    environment['PATH'] = str(Path(environment['SYSTEMROOT']) / 'System32')
    diagnostics_path = CHECKS / 'exe_environment.json'
    result = subprocess.run([str(moved_exe), '--self-check', '--diagnostics', str(diagnostics_path)],
                            cwd=working_dir, env=environment, timeout=90)
    assert result.returncode == 0, result.returncode
    diagnostics = json.loads(diagnostics_path.read_text(encoding='utf-8'))
    assert diagnostics['frozen'] and diagnostics['ok']
    assert diagnostics['version'] == APP_VERSION
    assert Path(diagnostics['application_dir']) == INPUTS
    assert all('_MEI' in path for path in diagnostics['module_paths'].values()), diagnostics
    result = subprocess.run([str(moved_exe), '--headless'], cwd=working_dir, env=environment, timeout=180)
    assert result.returncode == 1, result.returncode  # One intentionally corrupt JPEG.
    report = json.loads((out / '处理报告.json').read_text(encoding='utf-8'))
    check_name = 'exe'
else:
    report = engine.run_batch(INPUTS)
    check_name = 'source'

assert report['total_images'] == len(files) == 23, report
assert report['processed'] == 22 and report['errors'] == 1 and report['no_yellow'] == 1, report
assert report['output_files'] == 26, report['output_files']
assert len(engine.collect_images(INPUTS, out)) == len(files), 'Results were scanned again'
assert not report['cancelled']
verified_frames = 0
for record in report['images']:
    p = Path(record['input'])
    assert hashlib.sha256(p.read_bytes()).hexdigest() == hashes[str(p)], p
    if 'error' in record:
        assert p.name == '损坏.jpg' and 'UnidentifiedImageError' in record['error']
        continue
    with Image.open(p) as source:
        assert len(record['outputs']) == source.n_frames if hasattr(source, 'n_frames') else len(record['outputs']) == 1
        for index, output in enumerate(record['outputs']):
            source.seek(index)
            frame = engine.ImageOps.exif_transpose(source)
            mode = 'RGBA' if 'A' in frame.getbands() or 'transparency' in frame.info else 'RGB'
            before = np.array(frame.convert(mode))
            with Image.open(output) as converted:
                assert converted.format == 'PNG'
                after = np.array(converted.convert(mode))
            assert before.shape == after.shape
            mask = engine.yellow_mask(before[..., :3])
            assert np.array_equal(before[~mask], after[~mask]), p
            if mode == 'RGBA':
                assert np.array_equal(before[..., 3], after[..., 3]), p
            if p.name == '截图.png':
                main = (before[..., 0] == 206) & (before[..., 1] == 206) & (before[..., 2] == 0)
                assert main.any() and np.all(after[main, :3] == [168, 162, 9])
            verified_frames += 1

summary = {'passed': True, 'mode': check_name, 'input_images': len(files), 'verified_output_frames': verified_frames,
           'expected_corrupt_image_reported': True, 'mainstream_formats_tested': list(formats),
           'animations_and_multipage_tiff_tested': True, 'alpha_preserved': True, 'originals_unchanged': True,
           'outside_selection_unchanged': True, 'synthetic_oscilloscope_fixture': True}
(CHECKS / f'{check_name}_verification.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(summary, ensure_ascii=True))
