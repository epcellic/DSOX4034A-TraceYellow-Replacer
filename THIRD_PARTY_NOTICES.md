# 第三方组件说明

本仓库的应用源码使用 [MIT 许可证](LICENSE)。第三方组件保留各自的版权与许可证；仓库不包含其二进制包。

运行依赖为 Python、Pillow、NumPy、pillow-heif、PySide6-Essentials 和 shiboken6；构建依赖包括 PyInstaller。完整版本见 `requirements-lock.txt` 和 `requirements-build.txt`。

Qt / PySide6 的许可资料见 [Qt for Python 官方许可说明](https://doc.qt.io/qtforpython-6/licenses.html)。应用源码的 MIT 许可证不改变 Qt 或其他依赖的许可条款。

`package_release.py` 会从实际构建环境收集这些包所附的 LICENSE、COPYING、NOTICE 及 Python 许可证，放入便携包的“第三方许可”目录。发布二进制时应一并保留与该构建对应的许可文件。
