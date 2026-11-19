"""Portable entry point for the modern waveform color workspace."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from waveform_support import add_local_dependencies, application_dir, error_log, failure_message, report_failure


def main() -> int:
    parser = argparse.ArgumentParser(description="示波器黄色波形及同色标注批量换色。")
    parser.add_argument("source", nargs="?", type=Path, default=application_dir())
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--color", default="#A8A209", help="初始目标颜色，例如 #A8A209")
    parser.add_argument("--headless", action="store_true", help="不打开界面，直接处理指定路径")
    parser.add_argument("--self-check", action="store_true", help="检查内置运行组件")
    parser.add_argument("--diagnostics", type=Path)
    args = parser.parse_args()
    add_local_dependencies()
    import recolor_waveforms as engine

    target = engine.parse_color(args.color)
    diagnostics = engine.prepare_codecs()
    if args.self_check:
        import PIL
        import numpy
        import pillow_heif
        import PySide6
        from PySide6.QtCore import QLibraryInfo, qVersion
        from PySide6 import QtWidgets

        plugin = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)) / "platforms" / "qwindows.dll"
        if sys.platform == "win32" and not plugin.is_file():
            raise RuntimeError("程序中的 Windows 界面组件不完整。")
        diagnostics.update({
            "ok": True, "frozen": bool(getattr(sys, "frozen", False)),
            "application_dir": str(application_dir()), "qt_version": qVersion(),
            "windows_platform_plugin": str(plugin),
            "module_paths": {"Pillow": PIL.__file__, "NumPy": numpy.__file__, "HEIF": pillow_heif.__file__, "Qt": PySide6.__file__},
        })
        path = args.diagnostics or application_dir() / "环境检查.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(diagnostics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    if args.headless:
        report = engine.run_batch(args.source, args.output_dir, target)
        return 1 if report["errors"] else 0

    from waveform_ui import run_window

    return run_window(engine, args.source.expanduser().resolve(), args.output_dir, "#" + "".join(f"{c:02X}" for c in target))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        if "--headless" in sys.argv or "--self-check" in sys.argv:
            error_log(exc)
            if sys.stderr is not None:
                print(failure_message(exc), file=sys.stderr)
        else:
            report_failure(exc)
        raise SystemExit(2)
