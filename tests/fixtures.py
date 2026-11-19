"""Synthetic oscilloscope-like samples; no private screenshots are required."""
from PIL import Image, ImageDraw


def sample_image():
    scale = 3
    image = Image.new('RGB', (480 * scale, 240 * scale), 'white')
    draw = ImageDraw.Draw(image)
    for x in range(0, 480, 48):
        draw.line((x * scale, 0, x * scale, 240 * scale), fill='#d8d8d8', width=scale)
    for y in range(0, 240, 40):
        draw.line((0, y * scale, 480 * scale, y * scale), fill='#d8d8d8', width=scale)
    for y, ink in ((60, '#4d6cff'), (120, '#cece00'), (180, '#12dc00')):
        points = [(15, y), (65, y), (75, y - 25), (155, y - 25), (165, y),
                  (225, y), (235, y - 25), (315, y - 25), (325, y), (460, y)]
        draw.line([(x * scale, py * scale) for x, py in points], fill=ink, width=3 * scale)
    draw.rectangle((5 * scale, 5 * scale, 35 * scale, 25 * scale), fill='#505000')
    draw.text((13 * scale, 7 * scale), '1', fill='#f0f000', font_size=14 * scale)
    draw.text((380 * scale, 5 * scale), 'CH1', fill='#cece00', font_size=14 * scale)
    draw.text((380 * scale, 210 * scale), 'CH4', fill='#ef0088', font_size=14 * scale)
    return image.resize((480, 240), Image.Resampling.LANCZOS)
