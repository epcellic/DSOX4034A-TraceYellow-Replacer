#!/usr/bin/env python3
"""Batch-replace the yellow channel in these oscilloscope screenshots.

No arguments: scan this script's directory recursively and write PNG copies to
颜色替换结果, retaining the original folder structure. Originals are never edited.
Requires Pillow and NumPy. See 使用说明.md for examples and calibrated settings.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

from waveform_support import add_local_dependencies, application_dir, report_failure

add_local_dependencies()

try:
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps
except (ImportError, OSError) as exc:
    if __name__ == "__main__":
        report_failure(exc)
        raise SystemExit(2)
    raise


DEFAULT_COLOR = "#A8A209"
DEFAULT_OUTPUT_NAME = "颜色替换结果"
IMAGE_SUFFIXES = {
    ".png", ".apng", ".jpg", ".jpeg", ".jpe", ".jfif", ".bmp", ".dib",
    ".tif", ".tiff", ".gif", ".webp", ".avif", ".avifs", ".heic", ".heif",
    ".hif", ".jp2", ".j2k", ".jpx", ".jpf", ".mpo", ".tga", ".pcx",
    ".ppm", ".pgm", ".pbm", ".pnm", ".ico",
}
SKIP_DIRECTORIES = {DEFAULT_OUTPUT_NAME.casefold(), ".packaging", ".git", "__pycache__"}
HUE_TOLERANCE = 12.0  # Degrees either side of yellow (60 degrees).
SEED_HUE_TOLERANCE = 3.0
SEED_CHROMA = 24
MIN_CHROMA = 1  # Include the very faint antialiased fringe of the PNG traces.
BACKGROUND_RADIUS = 3
SOURCE_TRACE_LEVEL = 206.0  # Measured solid trace RGB is (206, 206, 0).


def prepare_codecs() -> dict:
    import pillow_heif
    from PIL import features

    pillow_heif.register_heif_opener()
    Image.init()
    checks = {name: bool(features.check(name)) for name in ("jpg", "zlib", "libtiff", "webp", "avif", "jpg_2000")}
    missing = [name for name, supported in checks.items() if not supported]
    if missing:
        raise RuntimeError("缺少图片格式解码器：" + ", ".join(missing) + "。请使用完整便携版，或重新安装 Pillow。")
    return {"codecs": checks, "heif": pillow_heif.__version__, "extensions": sorted(IMAGE_SUFFIXES)}


def parse_color(value: str) -> tuple[int, int, int]:
    value = value.removeprefix("#")
    if len(value) != 6:
        raise argparse.ArgumentTypeError("Color must be six hex digits, e.g. #A8A209")
    try:
        return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Invalid hex color") from exc


def yellow_mask(rgb: np.ndarray, hue_tolerance: float = HUE_TOLERANCE) -> np.ndarray:
    """Grow a mask from definite yellow into its faint, connected edge pixels.

    In the yellow hue sector, B is the smallest channel and hue - 60 equals
    60 * (G - R) / (max(R, G) - B). Testing chroma rather than saturation also
    selects near-white antialiasing without selecting neutral grid lines.
    Requiring connection to a strong yellow seed rejects isolated color noise
    around the other channels. Eight-neighbor growth retains diagonal lines.
    """
    red, green, blue = np.moveaxis(rgb.astype(np.float32), -1, 0)
    chroma = np.maximum(red, green) - blue
    hue_distance = 60.0 * np.abs(red - green)
    candidates = (
        (blue <= np.minimum(red, green))
        & (chroma >= MIN_CHROMA)
        & (hue_distance <= hue_tolerance * chroma)
    )
    mask = (
        candidates
        & (chroma >= SEED_CHROMA)
        & (hue_distance <= min(SEED_HUE_TOLERANCE, hue_tolerance) * chroma)
    )
    if not mask.any():
        return mask
    while True:
        expanded = (
            np.asarray(Image.fromarray(mask).filter(ImageFilter.MaxFilter(3)), dtype=bool)
            & candidates
        )
        if np.array_equal(expanded, mask):
            return mask
        mask = expanded


def replace_yellow(
    image: Image.Image,
    target: tuple[int, int, int] = (168, 162, 9),
    hue_tolerance: float = HUE_TOLERANCE,
) -> tuple[Image.Image, dict[str, int]]:
    """Recompose the selected color over the original neutral background.

    The instrument's solid yellow has B=0 at several brightnesses: the trace,
    text, and channel swatch differ. B in an antialiased edge thus comes from
    its white/gray background. Estimate background B from a local 7x7 maximum;
    alpha = 1 - B/background_B. Replacing only the foreground contribution
    gives the target RGB on the main trace/text and retains smooth edges.
    The dark yellow channel button must remain darker than its yellow digit;
    retain foreground shades below the measured trace level instead of
    flattening both its fill and its label into the same target RGB.
    """
    has_alpha = image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info
    working = image.convert("RGBA" if has_alpha else "RGB")
    pixels = np.array(working)
    rgb = pixels[..., :3]
    mask = yellow_mask(rgb, hue_tolerance)
    if has_alpha:
        mask &= pixels[..., 3] > 0
    count = int(mask.sum())
    if count == 0:
        return working, {
            "selected_pixels": 0, "changed_pixels": 0,
            "solid_pixels": 0, "exact_target_pixels": 0,
        }

    blue_image = Image.fromarray(rgb[..., 2])
    background = np.asarray(
        blue_image.filter(ImageFilter.MaxFilter(2 * BACKGROUND_RADIUS + 1)),
        dtype=np.float32,
    )[mask]
    blue = rgb[..., 2][mask].astype(np.float32)
    alpha = np.ones_like(blue)
    exposed_background = background > blue
    alpha[exposed_background] = (
        1.0 - blue[exposed_background] / background[exposed_background]
    )
    neutral = np.where(exposed_background, blue, 0.0)
    original_selected = rgb[mask].copy()
    source_chroma = original_selected[:, :2].max(axis=1).astype(np.float32) - blue
    colored_alpha = np.minimum(alpha, source_chroma / SOURCE_TRACE_LEVEL)
    replacement = np.clip(
        np.rint(neutral[:, None] + colored_alpha[:, None] * np.asarray(target)), 0, 255
    ).astype(np.uint8)
    rgb[mask] = replacement
    stats = {
        "selected_pixels": count,
        "changed_pixels": int(np.any(original_selected != replacement, axis=1).sum()),
        "solid_pixels": int((blue == 0).sum()),
        "exact_target_pixels": int(np.all(replacement == np.asarray(target), axis=1).sum()),
    }
    return Image.fromarray(pixels), stats


def collect_images(source: Path, output_dir: Path) -> list[Path]:
    if source.is_file():
        if source.suffix.lower() not in IMAGE_SUFFIXES:
            raise ValueError(f"Unsupported image type: {source.suffix}")
        return [source]
    if not source.is_dir():
        raise ValueError(f"Input does not exist: {source}")
    images = []
    for directory, subdirectories, filenames in os.walk(source, followlinks=False):
        parent = Path(directory)
        subdirectories[:] = [
            name for name in subdirectories
            if name.casefold() not in SKIP_DIRECTORIES
            and not (parent / name).resolve().is_relative_to(output_dir)
        ]
        for name in filenames:
            path = parent / name
            if path.suffix.lower() in IMAGE_SUFFIXES and not path.resolve().is_relative_to(output_dir):
                images.append(path)
    return sorted(images, key=lambda p: str(p).casefold())


def output_path(path: Path, source: Path, output_dir: Path, frame: int = 0, frames: int = 1) -> Path:
    relative = path.relative_to(source) if source.is_dir() else Path(path.name)
    if frames > 1:
        return output_dir / relative.parent / (relative.name + "_各帧") / f"帧{frame + 1:04d}.png"
    # Keeping the input extension for non-PNG files avoids foo.jpg/foo.png collisions.
    name = relative.name if relative.suffix.lower() == ".png" else relative.name + ".png"
    return output_dir / relative.parent / name


def save_png(image: Image.Image, destination: Path, metadata: dict) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            image.save(stream, format="PNG", **metadata)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def process_image(image, target=(168, 162, 9), hue_tolerance=HUE_TOLERANCE,
                  *, auto_crop=False, recolor=True, crop_padding=0):
    """One shared pipeline for preview, command line and all exported frames."""
    crop_info = None
    if auto_crop:
        from plot_crop import crop_plot
        working, crop_info = crop_plot(image, crop_padding)
    else:
        working = image
    if recolor:
        result, stats = replace_yellow(working, target, hue_tolerance)
    else:
        has_alpha = 'A' in working.getbands() or 'transparency' in working.info
        result = working.convert('RGBA' if has_alpha else 'RGB')
        stats = dict.fromkeys(('selected_pixels', 'changed_pixels', 'solid_pixels', 'exact_target_pixels'), 0)
    return result, stats, crop_info


def run_batch(
    source: Path,
    output_dir: Path | None = None,
    target: tuple[int, int, int] = (168, 162, 9),
    hue_tolerance: float = HUE_TOLERANCE,
    progress=None,
    should_cancel=None,
    *,
    auto_crop=False,
    recolor=True,
    crop_padding=0,
) -> dict:
    if not recolor and not auto_crop:
        raise ValueError('请选择换色或自动裁剪')
    if isinstance(crop_padding, bool) or not isinstance(crop_padding, int) or not 0 <= crop_padding <= 64:
        raise ValueError('裁剪留边必须是 0–64 像素的整数')
    source = source.expanduser().resolve()
    base = source if source.is_dir() else source.parent
    output_dir = (output_dir or base / DEFAULT_OUTPUT_NAME).expanduser().resolve()
    if source == output_dir or (source.is_dir() and source.is_relative_to(output_dir)):
        raise ValueError("结果文件夹必须与原图文件夹分开，不能覆盖原图。")
    files = collect_images(source, output_dir)
    if not files:
        raise ValueError("输入路径中没有找到支持的图片。\n请选择图片文件夹或单张图片。程序会包含所有子文件夹，并跳过输出目录。")
    inputs = {path.resolve() for path in files}
    if any(output_path(path, source, output_dir).resolve() in inputs for path in files):
        raise ValueError("输出路径与原图冲突，请选择单独的结果文件夹。")
    output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    cancelled = False
    if progress:
        progress(0, len(files), None, None)
    for index, path in enumerate(files, 1):
        if should_cancel and should_cancel():
            cancelled = True
            break
        outputs = []
        totals = {key: 0 for key in ("selected_pixels", "changed_pixels", "solid_pixels", "exact_target_pixels")}
        record = {"input": str(path), "outputs": outputs, "recolor_enabled": recolor}
        crop_frames = []
        if auto_crop:
            record['crop_frames'] = crop_frames
        try:
            with Image.open(path) as original:
                frames = getattr(original, "n_frames", 1)
                for frame in range(frames):
                    if should_cancel and should_cancel():
                        cancelled = True
                        record["cancelled"] = True
                        break
                    original.seek(frame)
                    image = ImageOps.exif_transpose(original)
                    result, stats, crop_info = process_image(image, target, hue_tolerance,
                        auto_crop=auto_crop, recolor=recolor, crop_padding=crop_padding)
                    metadata = {key: image.info[key] for key in ("icc_profile", "dpi") if key in image.info}
                    destination = output_path(path, source, output_dir, frame, frames)
                    if destination.resolve() in inputs:
                        raise ValueError("输出路径与原图冲突，已停止写入。")
                    save_png(result, destination, metadata)
                    outputs.append(str(destination))
                    if crop_info is not None:
                        crop_frames.append({'frame': frame + 1, **crop_info})
                    for key in totals:
                        totals[key] += stats[key]
                record.update({"frames": frames, **totals})
                if outputs:
                    record["output"] = outputs[0]
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
        records.append(record)
        if progress:
            progress(index, len(files), path, record)
        if cancelled:
            break
    completed = [record for record in records if "error" not in record and not record.get("cancelled")]
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "target_color": "#" + "".join(f"{channel:02X}" for channel in target),
        "operation": 'recolor-crop' if auto_crop and recolor else 'crop' if auto_crop else 'recolor',
        "auto_crop": auto_crop,
        "recolor_enabled": recolor,
        "crop_padding": crop_padding,
        "cropped_frames": sum(frame['applied'] for record in records for frame in record.get('crop_frames', [])),
        "crop_not_detected_frames": sum(not frame['detected'] for record in records for frame in record.get('crop_frames', [])),
        "hue_tolerance_degrees": hue_tolerance,
        "seed_hue_tolerance_degrees": min(SEED_HUE_TOLERANCE, hue_tolerance),
        "seed_chroma": SEED_CHROMA,
        "min_chroma": MIN_CHROMA,
        "source_trace_level": SOURCE_TRACE_LEVEL,
        "source": str(source),
        "output_dir": str(output_dir),
        "total_images": len(files),
        "processed": len(completed),
        "images_with_yellow": sum(record["selected_pixels"] > 0 for record in completed),
        "no_yellow": sum(record["selected_pixels"] == 0 for record in completed) if recolor else 0,
        "output_files": sum(len(record["outputs"]) for record in records),
        "errors": sum("error" in record for record in records),
        "cancelled": cancelled,
        "images": records,
    }
    report_path = output_dir / "处理报告.json"
    temporary = report_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", nargs="?", type=Path, default=application_dir(),
        help="An image or a directory (directories are scanned recursively)",
    )
    parser.add_argument("--output-dir", type=Path, help="Directory for the PNG copies")
    parser.add_argument("--color", type=parse_color, default=parse_color(DEFAULT_COLOR))
    parser.add_argument("--hue-tolerance", type=float, default=HUE_TOLERANCE)
    parser.add_argument('--mode', choices=('recolor', 'recolor-crop', 'crop'), default='recolor')
    parser.add_argument('--crop-padding', type=int, default=0, help='Extra pixels around the detected plot (0-64)')
    args = parser.parse_args()
    if not 0 <= args.hue_tolerance <= 30:
        parser.error("--hue-tolerance must be between 0 and 30 degrees")
    if not 0 <= args.crop_padding <= 64:
        parser.error('--crop-padding must be between 0 and 64 pixels')
    prepare_codecs()

    def progress(index, total, path, record):
        if path is not None:
            detail = record.get("error") or f"{record.get('changed_pixels', 0)} pixels"
            print(f"[{index}/{total}] {path.name}: {detail}")

    report = run_batch(args.source, args.output_dir, args.color, args.hue_tolerance, progress,
        auto_crop=args.mode != 'recolor', recolor=args.mode != 'crop', crop_padding=args.crop_padding)
    print(f"Done: {report['processed']}/{report['total_images']} images; target {report['target_color']}; originals preserved.")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        report_failure(exc)
        raise SystemExit(2)
