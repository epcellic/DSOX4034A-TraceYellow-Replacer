"""Generated full instrument screenshots for graticule localisation tests."""
import math
from PIL import Image, ImageDraw


def scope_image():
    image = Image.new('RGB', (1200, 900), '#dadada')
    draw = ImageDraw.Draw(image)
    box = (24, 130, 975, 800)
    left, top, right, bottom = box
    draw.rectangle((left, top, right - 1, bottom - 1), fill='white', outline='#222222', width=1)
    for index in range(1, 10):
        x = round(left + (right - left) * index / 10)
        draw.line((x, top + 1, x, bottom - 2), fill='#d2d2d2')
    for index in range(1, 8):
        y = round(top + (bottom - top) * index / 8)
        draw.line((left + 1, y, right - 2, y), fill='#d2d2d2')
    for channel, ink in enumerate(('#526fea', '#cece00', '#e90089', '#22dd00')):
        points = []
        for x in range(left + 2, right - 2):
            phase = (x - left) / (right - left) * 6 * math.pi
            y = top + 85 + channel * 145 + (38 * math.sin(phase) if channel % 2 == 0 else 32 * (1 if math.sin(phase) > 0 else -1))
            points.append((x, round(y)))
        draw.line(points, fill=ink, width=2)
    for index in range(8):
        draw.text((left + 5, top + 8 + index * 78), f'{50-index*10}.0', fill='#6d7300', font_size=13)
    for index in range(5):
        draw.text((left + 85 + index * 175, bottom - 21), f'{index*100-200}ns', fill='#6d7300', font_size=13)
    draw.text((20, 20), 'KEYSIGHT  DSO-X 4034A', fill='#404040', font_size=25)
    draw.rectangle((30, 65, 55, 105), fill='#cece00')
    draw.text((70, 72), 'CH1  5.00V    50.00ns', fill='#404040', font_size=18)
    draw.text((1005, 145), 'Measure', fill='#404040', font_size=20)
    draw.text((1005, 210), '6.78MHz', fill='#404040', font_size=17)
    draw.text((30, 840), 'Cursor menu', fill='#404040', font_size=18)
    return image, box
