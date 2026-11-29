"""Locate a Keysight light-background graticule without fixed screen coordinates.

A bright rectangle alone is insufficient: regularly spaced horizontal and
vertical grid lines and a coloured trace must also be present. Unknown images
fail conservatively and retain their full extent.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from PIL import Image, ImageFilter


@dataclass(frozen=True)
class PlotDetection:
    box: tuple[int, int, int, int] | None
    image_size: tuple[int, int]
    confidence: float
    reason: str
    vertical_lines: int = 0
    horizontal_lines: int = 0

    @property
    def detected(self):
        return self.box is not None

    def to_dict(self):
        return {'detected': self.detected, 'box': list(self.box) if self.box else None,
                'original_size': list(self.image_size), 'confidence': round(self.confidence, 3),
                'reason': self.reason, 'vertical_grid_lines': self.vertical_lines,
                'horizontal_grid_lines': self.horizontal_lines}


def _components(mask):
    """Run-length connected components; cost is proportional to scanline runs."""
    parents, boxes, areas = [], [], []

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    previous = []
    for y, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.pad(row.astype(np.int8), (1, 1))))
        current = []
        cursor = 0
        for left, right in zip(edges[::2], edges[1::2]):
            index = len(parents)
            parents.append(index)
            boxes.append([int(left), y, int(right), y + 1])
            areas.append(int(right - left))
            while cursor < len(previous) and previous[cursor][1] < left:
                cursor += 1
            for old_left, old_right, old_index in previous[cursor:]:
                if old_left > right:
                    break
                a, b = root(index), root(old_index)
                if a != b:
                    parents[b] = a
            current.append((int(left), int(right), index))
        previous = current
    groups = {}
    for index, (left, top, right, bottom) in enumerate(boxes):
        key = root(index)
        if key not in groups:
            groups[key] = [left, top, right, bottom, areas[index]]
        else:
            group = groups[key]
            group[0], group[1] = min(group[0], left), min(group[1], top)
            group[2], group[3] = max(group[2], right), max(group[3], bottom)
            group[4] += areas[index]
    return list(groups.values())


def _line_centres(profile, coverage=.48):
    hits = np.flatnonzero(profile >= coverage)
    if not len(hits):
        return np.empty(0)
    clusters = np.split(hits, np.flatnonzero(np.diff(hits) > 2) + 1)
    return np.array([float(group.mean()) for group in clusters])


def _periodic(centres, length, minimum):
    interior = centres[(centres > length * .02) & (centres < length * .98)]
    if len(interior) < minimum:
        return False, 0.
    gaps = np.diff(interior)
    spacing = float(np.median(gaps))
    if spacing < max(5, length * .035) or spacing > length * .27:
        return False, 0.
    consistent = float(np.mean(np.abs(gaps - spacing) <= max(2., spacing * .18)))
    span = float((interior[-1] - interior[0]) / length)
    return consistent >= .75 and span >= .42, consistent


def _grid_score(rgb):
    minimum = rgb.min(axis=2)
    maximum = rgb.max(axis=2)
    background = float(np.percentile(minimum, 85))
    grid = (maximum.astype(np.int16) - minimum <= 18) & (minimum >= 45) & (maximum < background - 8)
    vertical = _line_centres(grid.mean(axis=0))
    horizontal = _line_centres(grid.mean(axis=1))
    vx, regular_x = _periodic(vertical, rgb.shape[1], 4)
    hy, regular_y = _periodic(horizontal, rgb.shape[0], 3)
    coloured = (maximum.astype(np.int16) - minimum > 55) & (maximum > 110)
    ys, xs = np.nonzero(coloured)
    trace = len(xs) >= max(35, rgb.shape[0] * rgb.shape[1] * .0005)
    trace = trace and np.ptp(xs) >= rgb.shape[1] * .38
    return bool(vx and hy and trace), len(vertical), len(horizontal), (regular_x + regular_y) / 2


def _refine_edge(image, box, side, radius, threshold):
    """Resolve thumbnail rounding against full-resolution white/frame edges."""
    left, top, right, bottom = box
    horizontal = side in ('left', 'right')
    if horizontal:
        edge = left if side == 'left' else right
        low, high = max(0, edge - radius), min(image.width, edge + radius + 1)
        span0, span1 = top + (bottom - top) // 6, bottom - (bottom - top) // 6
        strip = image.crop((low, span0, high, span1)).convert('RGB')
    else:
        edge = top if side == 'top' else bottom
        low, high = max(0, edge - radius), min(image.height, edge + radius + 1)
        span0, span1 = left + (right - left) // 6, right - (right - left) // 6
        strip = image.crop((span0, low, span1, high)).convert('RGB')
    pixels = np.asarray(strip)
    minimum, maximum = pixels.min(axis=2), pixels.max(axis=2)
    axis = 0 if horizontal else 1
    bright = ((minimum >= threshold) & (maximum.astype(np.int16) - minimum <= 38)).mean(axis=axis)
    dark = (maximum < 170).mean(axis=axis)
    hits = np.flatnonzero(bright >= .65)
    if not len(hits):
        return edge
    leading = side in ('left', 'top')
    boundary = int(hits[0]) if leading else int(hits[-1]) + 1
    cursor = boundary - 1 if leading else boundary
    count = 0
    while 0 <= cursor < len(dark) and dark[cursor] >= .55:
        count += 1
        cursor += -1 if leading else 1
    # A narrow dark stroke is the frame. A broad dark area is instrument UI.
    frame = count if 0 < count <= max(5, radius // 2) else 1
    return max(0, low + boundary - frame) if leading else min(image.width if horizontal else image.height, low + boundary + frame)


def detect_plot(image: Image.Image) -> PlotDetection:
    size = image.size
    if size[0] < 120 or size[1] < 90:
        return PlotDetection(None, size, 0., '图片过小，无法可靠识别波形框')
    # Bound analysis cost; export and the final boundary remain in original pixels.
    preview = image.convert('RGBA')
    preview.thumbnail((1800, 1400), Image.Resampling.LANCZOS)
    rgba = np.asarray(preview)
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    minimum = rgb.min(axis=2)
    maximum = rgb.max(axis=2)
    visible = alpha > 240
    if visible.sum() < minimum.size * .15:
        return PlotDetection(None, size, 0., '没有足够的不透明绘图区')
    peak = float(np.percentile(minimum[visible], 98))
    if peak < 190:
        return PlotDetection(None, size, 0., '没有找到浅色网格绘图区')
    bright = visible & (minimum >= max(180., peak - 28)) & (maximum.astype(np.int16) - minimum <= 38)
    # Close thin grid/trace strokes so each plot is one solid bright component.
    small_width = min(850, preview.width)
    small_height = max(1, round(preview.height * small_width / preview.width))
    compact = Image.fromarray(bright.astype(np.uint8) * 255).resize((small_width, small_height), Image.Resampling.NEAREST)
    compact = compact.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
    candidates = []
    for left, top, right, bottom, area in _components(np.asarray(compact) > 127):
        width, height = right - left, bottom - top
        if width < max(100, small_width * .28) or height < max(70, small_height * .24):
            continue
        if not .8 <= width / height <= 3.5 or area < small_width * small_height * .12:
            continue
        fill = area / (width * height)
        if fill < .84:
            continue
        x0, x1 = int(left * preview.width / small_width), math.ceil(right * preview.width / small_width)
        y0, y1 = int(top * preview.height / small_height), math.ceil(bottom * preview.height / small_height)
        valid, vertical, horizontal, regularity = _grid_score(rgb[y0:y1, x0:x1])
        if valid:
            score = width * height * fill * (.8 + .2 * regularity)
            candidates.append((score, (x0, y0, x1, y1), vertical, horizontal, fill))
    if not candidates:
        return PlotDetection(None, size, 0., '未找到同时包含规则网格和波形的矩形框，保留整图')
    candidates.sort(reverse=True)
    score, box, vertical, horizontal, fill = candidates[0]
    if len(candidates) > 1 and candidates[1][0] > score * .75:
        return PlotDetection(None, size, 0., '发现多个相近的绘图区，无法确定，保留整图')
    # Include the thin frame around the white interior, without UI-sized margins.
    sx, sy = size[0] / preview.width, size[1] / preview.height
    x0 = max(0, math.floor(box[0] * sx) - max(1, math.ceil(sx)))
    y0 = max(0, math.floor(box[1] * sy) - max(1, math.ceil(sy)))
    x1 = min(size[0], math.ceil(box[2] * sx) + max(1, math.ceil(sx)))
    y1 = min(size[1], math.ceil(box[3] * sy) + max(1, math.ceil(sy)))
    rough = (x0, y0, x1, y1)
    radius_x = max(5, math.ceil(size[0] / small_width) * 3)
    radius_y = max(5, math.ceil(size[1] / small_height) * 3)
    threshold = max(180., peak - 28)
    x0 = _refine_edge(image, rough, 'left', radius_x, threshold)
    x1 = _refine_edge(image, rough, 'right', radius_x, threshold)
    y0 = _refine_edge(image, rough, 'top', radius_y, threshold)
    y1 = _refine_edge(image, rough, 'bottom', radius_y, threshold)
    return PlotDetection((x0, y0, x1, y1), size, min(.99, .8 + fill * .16),
                         '已识别波形网格框', vertical, horizontal)


def crop_plot(image: Image.Image, padding=0):
    if isinstance(padding, bool) or not isinstance(padding, int) or not 0 <= padding <= 64:
        raise ValueError('裁剪留边必须是 0–64 像素的整数')
    detection = detect_plot(image)
    info = detection.to_dict()
    info['padding'] = padding
    box = detection.box
    if box is not None:
        box = (max(0, box[0] - padding), max(0, box[1] - padding),
               min(image.width, box[2] + padding), min(image.height, box[3] + padding))
        result = image.crop(box)
    else:
        result = image.copy()
    info['box'] = list(box) if box else None
    info['applied'] = box is not None and box != (0, 0, image.width, image.height)
    info['output_size'] = list(result.size)
    return result, info
