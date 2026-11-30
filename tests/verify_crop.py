from pathlib import Path
import argparse
import hashlib
import io
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from waveform_support import add_local_dependencies
add_local_dependencies()
from plot_crop import crop_plot, detect_plot
from plot_fixtures import scope_image
import recolor_waveforms as engine
from PIL import Image
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--example', type=Path)
args = parser.parse_args()
engine.prepare_codecs()
qa = ROOT / '.packaging' / 'crop_qa'
inputs = qa / 'inputs'
inputs.mkdir(parents=True, exist_ok=True)
original, expected = scope_image()

def check(image, expected_box, tolerance=4):
    detection = detect_plot(image)
    assert detection.detected, detection
    assert max(abs(a - b) for a, b in zip(detection.box, expected_box)) <= tolerance, (detection, expected_box)
    output, info = crop_plot(image)
    assert np.array_equal(np.asarray(output), np.asarray(image.crop(detection.box)))
    return info

check(original, expected)
for size in ((600, 450), (1920, 1440), (2400, 1800)):
    image = original.resize(size, Image.Resampling.LANCZOS)
    expected_box = tuple(round(value * size[index % 2] / original.size[index % 2]) for index, value in enumerate(expected))
    check(image, expected_box, tolerance=6)
buffer = io.BytesIO()
original.save(buffer, format='JPEG', quality=72)
buffer.seek(0)
with Image.open(buffer) as jpeg:
    check(jpeg, expected, tolerance=5)
canvas = Image.new('RGB', (1360, 1040), 'white')
canvas.paste(original, (80, 70))
check(canvas, tuple(value + (80 if index % 2 == 0 else 70) for index, value in enumerate(expected)))
# Closing the bright mask must preserve the frame between white controls and the plot.
white_controls = Image.new('RGB', original.size, 'white')
white_controls.paste(original.crop(expected), expected[:2])
check(white_controls, expected, tolerance=0)
white_controls.paste('#dadada', (expected[2] + 3, expected[1] - 30, white_controls.width, white_controls.height))
check(white_controls, expected, tolerance=0)
crop, _ = crop_plot(original)
recropped, info = crop_plot(crop)
assert info['detected'] and not info['applied'] and recropped.size == crop.size
dark_grid = crop.copy()
division = dark_grid.width // 5
dark_grid.paste('#606060', (division, 0, division + 1, dark_grid.height))
check(dark_grid, (0, 0, *dark_grid.size), tolerance=0)
for image in (Image.new('RGB', (1200, 900), 'white'), Image.new('RGB', (1200, 900), '#161616'),
              Image.new('RGBA', (1200, 900), (255, 255, 255, 0)), Image.new('RGB', (60, 40), 'white')):
    output, info = crop_plot(image)
    assert not info['detected'] and np.array_equal(np.asarray(output), np.asarray(image))
# A page with two similarly sized plots should not silently select one.
pair = Image.new('RGB', (2000, 760), '#888888')
mini = crop.resize((900, 640))
pair.paste(mini, (30, 60))
pair.paste(mini, (1060, 60))
assert not detect_plot(pair).detected
rgba = original.convert('RGBA')
rgba.putalpha(Image.fromarray(np.tile(np.linspace(241, 255, original.width, dtype=np.uint8), (original.height, 1))))
output, info = crop_plot(rgba, 4)
assert np.array_equal(np.asarray(output), np.asarray(rgba.crop(info['box'])))
assert info['box'][0] < detect_plot(rgba).box[0]

folder = inputs / 'nested'
folder.mkdir(exist_ok=True)
original.save(inputs / '01_scope.png')
original.resize((600, 450)).save(folder / '02_small.jpg', quality=90)
Image.new('RGB', (400, 300), 'white').save(inputs / '03_unknown.png')
rgba.save(inputs / '04_alpha.png')
original.save(inputs / '05_frames.tiff', save_all=True, append_images=[original.resize((600, 450))])
hashes = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs.rglob('*') if path.is_file()}
report = engine.run_batch(inputs, qa / 'crop_only', auto_crop=True, recolor=False)
assert report['processed'] == 5 and report['errors'] == 0 and report['output_files'] == 6
assert report['cropped_frames'] == 5 and report['crop_not_detected_frames'] == 1, report
for record in report['images']:
    with Image.open(record['input']) as opened:
        for frame_index, path in enumerate(record['outputs']):
            opened.seek(frame_index)
            frame = engine.ImageOps.exif_transpose(opened)
            box = record['crop_frames'][frame_index]['box']
            expected_image = frame.crop(box) if box else frame
            mode = 'RGBA' if 'A' in expected_image.getbands() else 'RGB'
            with Image.open(path) as actual:
                assert np.array_equal(np.asarray(actual.convert(mode)), np.asarray(expected_image.convert(mode)))
converted = engine.run_batch(inputs / '01_scope.png', qa / 'recolor_crop', auto_crop=True, target=(42, 98, 216))
assert converted['cropped_frames'] == 1 and converted['images_with_yellow'] == 1
with Image.open(converted['images'][0]['output']) as actual:
    expected_image, _, _ = engine.process_image(original, (42, 98, 216), auto_crop=True)
    assert np.array_equal(np.asarray(actual), np.asarray(expected_image))
assert all(hashlib.sha256(path.read_bytes()).hexdigest() == digest for path, digest in hashes.items())
if args.example:
    with Image.open(args.example) as example:
        result, info = crop_plot(example)
        assert info['detected'], info
        result.save(qa / '用户示例_自动裁剪.png')
        print(json.dumps({'example': info}), flush=True)
summary = {'passed': True, 'scaled_screenshots_and_jpeg': True, 'outside_white_canvas_ignored': True,
           'thin_frame_with_white_surroundings': True, 'idempotent_on_cropped_plot': True,
           'ambiguous_and_unknown_keep_original': True,
           'alpha_preserved': True, 'crop_only_exact_pixels': True, 'recolor_and_crop': True,
           'recursive_and_multiframe': True, 'original_files_unchanged': True}
(qa / 'crop_verification.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(json.dumps(summary), flush=True)
