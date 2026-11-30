"""Standard-library-only startup diagnostics for the portable application."""

from __future__ import annotations

import ctypes
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import traceback

APP_VERSION = '2.1.1'
EXE_NAME = f'示波器黄色替换_v{APP_VERSION}.exe'


def application_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def add_local_dependencies() -> None:
    if not getattr(sys, "frozen", False):
        local = application_dir() / ".packaging" / "deps"
        if local.is_dir():
            sys.path.insert(0, str(local))


def show_error(title: str, message: str) -> None:
    """Works even when Python's Tk, Pillow, or NumPy cannot be imported."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10 | 0x40000)
    elif sys.stderr is not None:
        print(f"{title}\n{message}", file=sys.stderr)


def error_log(exc: BaseException) -> Path | None:
    detail = "".join(traceback.format_exception(exc))
    text = f"\n[{datetime.now(timezone.utc).isoformat()}]\n{detail}"
    for directory in (application_dir(), Path(tempfile.gettempdir())):
        try:
            path = directory / "示波器黄色替换_错误日志.txt"
            with path.open("a", encoding="utf-8") as stream:
                stream.write(text)
            return path
        except OSError:
            continue
    return None


def failure_message(exc: BaseException) -> str:
    missing = getattr(exc, "name", "") or ""
    packages = {"PIL": "Pillow", "numpy": "NumPy", "pillow_heif": "pillow-heif", "PySide6": "Qt 6 / PySide6", "shiboken6": "Qt 6 / Shiboken6"}
    component = packages.get(missing.split(".")[0], missing)
    dependency_failure = isinstance(exc, (ImportError, ModuleNotFoundError)) or (
        isinstance(exc, OSError) and (getattr(exc, "winerror", None) in {126, 127, 193})
    ) or "DLL load failed" in str(exc)
    if dependency_failure:
        message = f"缺少或无法加载运行组件：{component or '图片处理库 / 动态链接库'}。\n\n"
        if getattr(sys, "frozen", False):
            message += "EXE 已内置 Python 和图片处理库，无需安装 Python。请重新解压完整程序包，并检查程序文件是否被安全软件隔离。\n\n"
        else:
            message += (
                "源码版请使用当前 Python 安装依赖：\n"
                f'"{sys.executable}" -m pip install Pillow numpy pillow-heif PySide6-Essentials\n\n'
                "也可以直接使用随包提供的 EXE。\n\n"
            )
    else:
        message = "程序未能完成处理。请根据下面的原因检查图片或文件夹。\n\n"
    return message + f"具体原因：{type(exc).__name__}: {exc}"


def report_failure(exc: BaseException) -> None:
    path = error_log(exc)
    message = failure_message(exc)
    if path is not None:
        message += f"\n\n详细日志：{path}"
    show_error("示波器黄色替换 — 运行错误", message)
