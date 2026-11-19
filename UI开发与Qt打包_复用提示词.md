# Windows 现代桌面 UI 与 Qt 打包复用提示词

## 这次软件实际使用的技术

以下版本来自已交付程序的版本清单、源码依赖锁定文件和打包后自检结果。

| 组件 | 本次版本 / 方案 | 用途 |
| --- | --- | --- |
| Python | 3.12.6，Windows x64 | 程序运行环境 |
| PySide6-Essentials | 6.12.0 | 提供 QtCore、QtGui、QtWidgets 等基础模块及 Qt 二进制库 |
| Qt 运行时 | 6.12.0，打包后的 `qVersion()` 已确认 | 窗口、控件、绘图、事件和高 DPI 支持 |
| shiboken6 | 6.12.0 | PySide6 的 Python / C++ 绑定支持，需与 PySide6 版本匹配 |
| Qt Widgets + Fusion | 自定义 QSS、QPalette、QPainter | 页面式布局、卡片、按钮、选色窗口、图标和预览 |
| PyInstaller | 6.20.0 | 将 Python、Qt、图片库及运行组件打包成独立 EXE |
| Pillow / NumPy / pillow-heif | 12.2.0 / 2.2.6 / 1.8.1 | 图片读取、像素处理及 HEIC / HEIF 支持，与界面样式无关 |

界面样式由 Qt Widgets 配合自定义 QSS 和 QPainter 实现。当前项目没有使用第三方 Fluent UI 控件库。界面是采用页面式布局的本地桌面窗口；保留原生 Windows 标题栏和窗口边框。

`PySide6-Essentials` 是安装包名，代码里使用 `from PySide6...` 导入。安装此项目的匹配 wheel 后已有所需 Qt 二进制库，无需另外安装 Qt SDK 来运行该源码。

本次的主要界面设置：Fusion 控件风格；显式浅色 QPalette；Microsoft YaHei UI 字体；布局管理器、QScrollArea 和宽窄窗口重排；Qt 6 高 DPI 支持与 PassThrough 缩放取整策略；QThread 执行扫描、预览和导出。

## 本次 Qt 报错的原因与修复

报错原文：

```text
ImportError: DLL load failed while importing QtCore: 找不到指定的程序。
```

本次查明的原因是：构建进程的 PATH 中存在其他工具目录，PyInstaller 收集到了随 Poppler 附带的第三方 `icuuc.dll`。它与当前 Qt 所需的 ICU 接口不匹配。源码可以运行，打包后的 EXE 却在导入 QtCore 时失败。

最终修复在 `build_portable.ps1` 和 `package_release.py` 中：

1. 构建期间临时收窄 PATH，仅保留 Windows 系统目录、当前 Python 目录和当前 PySide6 目录；结束后恢复进程原有环境。
2. 从当前 PySide6 包定位并收集匹配的 VC 运行库，例如 `msvcp140*.dll`、`vcruntime140*.dll` 和 `concrt140.dll`，避免与 Python 附带的旧副本混用。此项作为匹配运行库的打包措施保留；不能把它单独说成此次已证实的根因。
3. 本项目这套 Qt / Windows 构建使用系统 ICU，不收集上述第三方 `icuuc.dll`；发行脚本检查 EXE 内容，发现误收集时中止打包。
4. 验证 Qt 平台插件 `PySide6/plugins/platforms/qwindows.dll` 存在并能创建实际窗口。
5. Python 向 PowerShell 返回中文目录时，采用 JSON 编码及解码，避免控制台编码导致路径损坏。

“不要打包 icuuc.dll”是本项目已验证组合的处理方式。以后若更换 Qt 构建、系统或平台，应重新核对实际依赖；同一错误文字可能有其他原因。

## 可直接复制给 AI 的提示词

```text
请为我开发一个现代 Windows 桌面工具。具体业务功能是：【在这里填写功能】。

沿用以下已经验证过的 UI 与打包方案，并先验证最小 EXE 能独立启动，再开发完整业务界面。

一、技术基线
- 使用 Windows x64 Python 3.12；参考项目实际使用 Python 3.12.6。
- 使用 PySide6-Essentials==6.12.0、shiboken6==6.12.0，Qt 运行时应为 6.12.0；使用 Qt Widgets、QtGui、QtCore。
- 使用 PyInstaller==6.20.0 构建独立程序。
- 上述是已验证的基线。只有目标平台或依赖兼容性确实要求调整时才更改，并记录原因及回归验证结果。不要为一次 DLL 报错反复盲目升级、降级或重装 Qt。
- 在独立虚拟环境里安装并锁定依赖，用同一个 Python 解释器安装、运行、构建。不混装多个 Qt Python 绑定。无需另装 Qt SDK。
- 若涉及同类图片处理，可复用 Pillow==12.2.0、numpy==2.2.6、pillow-heif==1.8.1；其他业务按实际需要选择依赖。

二、界面要求
- 使用 Qt Widgets + Fusion + 自定义 QSS / QPalette，实现现代页面式桌面 UI：浅色背景、白色卡片、统一间距与圆角、清晰按钮层级和完整交互状态。自定义控件或图标使用 QPainter。不要仅安装 Qt 后直接交付默认样式。
- 保留 Windows 原生标题栏和窗口边框。使用布局管理器、响应式重排和滚动区域；初始及最小窗口尺寸参考屏幕可用区域，避免主要操作超出屏幕。
- 显式配置 Microsoft YaHei UI 等合适字体和浅色调色板，检查系统深色模式下的文字与背景对比。
- 使用 Qt 6 自带高 DPI 支持和逻辑像素；需要时在 QApplication 创建前配置 PassThrough。避免额外手动放大所有控件导致重复缩放。
- 检查 100%、150%、200% 缩放和窄窗口下的文字、输入框、按钮及选色窗口。测试模拟缩放时记录实际 devicePixelRatio，不把模拟测试说成真实硬件测试。
- 扫描、预览计算、批量处理放入工作线程，使用信号更新界面；保证界面可操作、取消可控、关闭时线程安全。

三、先验证运行环境和最小成品
- 先记录 Python 版本/位数、PySide6 与 shiboken6 版本、QtCore.qVersion()、模块实际加载位置、Qt 插件路径。
- 建立只有一个窗口的最小程序，先运行源码，再用 PyInstaller 生成可诊断的最小 EXE，实际启动后再继续扩展。
- Qt DLL、PySide6、shiboken6、平台插件及 VC 运行库必须来自匹配的环境。用 PyInstaller 的 Qt hook 收集依赖，并确认 qwindows.dll 被正确收集，不复制整套其他应用的 Qt 目录。
- 构建期间临时清理 PATH 中其他应用的 DLL 目录，包括 Poppler、其他 Qt 工具等；保留必要的系统、当前 Python 和 PySide6 路径。检查外部 PYTHONPATH、PYTHONHOME、QT_PLUGIN_PATH 等是否污染环境。只调整当前构建进程，并在结束后恢复。
- 中文路径跨 Python / PowerShell 传递时使用明确编码或 JSON，避免乱码路径。

四、QtCore DLL 错误的排查顺序
若出现 “DLL load failed while importing QtCore / 找不到指定的程序”，先区分：源码也失败，还是仅打包后失败。保留完整异常，检查 Python 位数、绑定版本、实际 DLL 依赖、加载来源及导出符号；不要直接判断为没安装 Qt。
参考项目曾因 PATH 中 Poppler 自带的 icuuc.dll 被误打包而失败，最终通过收窄构建 PATH、排除这个错误来源并使用匹配运行库修复。该项目当前 Qt 构建使用 Windows 系统 ICU，发行检查禁止夹带上述第三方 icuuc.dll。更换 Qt 构建时先确认依赖，不把排除 ICU 当成所有项目的通用结论。
若 QtCore 可以导入但提示找不到 Windows 平台插件，再重点检查 qwindows.dll 的收集目录、版本和依赖。可以对诊断运行临时启用 QT_DEBUG_PLUGINS。不要混淆 QtCore 导入失败和平台插件加载失败。
修复构建环境后清理相关旧构建产物，重新构建再验证，不继续使用污染环境产生的缓存。

五、交付验收
- 最终提供不要求用户安装 Python 或 pip 包的 EXE，并一并提供源码、锁定依赖、构建脚本、说明及必要的第三方许可证。
- 测试最终交付的那个 EXE：移到另一个中文目录、从无关工作目录启动，在没有开发环境路径帮助的条件下检查启动和主要业务流程。条件允许时再用没有安装 Python 的干净 Windows 环境验证；如未做，应如实注明。
- 实际打开成品窗口并测试关键交互。源码运行成功、模块导入成功或打包命令成功，都不能代替成品验收。
- 加入环境自检和错误日志；无控制台模式下不能假定 stdout/stderr 存在。GUI 错误用清楚提示，批处理失败写日志并返回非零退出码，避免测试被弹窗阻塞。
- 记录版本、输出路径和 SHA-256，核对正在测试的是本次新版，避免误用桌面旧副本。
- 如果要求同时支持 Win10/Win11，核对指定 Qt 版本的官方平台范围。本项目 Qt 6.12 对应 Win10 1809+ / Win11 x64；只报告实际完成的系统和缩放测试。

请按“依赖与最小成品验证 → UI 骨架和 DPI 检查 → 业务功能 → 成品独立运行验收 → 源码归档”的顺序执行，并在发现环境问题时按证据定位原因。
```

## 参考与本地证据

- [Qt for Python 包构成](https://doc.qt.io/qtforpython-6/package_details.html)：Essentials / Addons / shiboken6 与 Qt 二进制库的关系。
- [Qt 高 DPI 文档](https://doc.qt.io/qt-6/highdpi.html)：逻辑像素、Windows 缩放及测试方法。
- [Qt 支持平台](https://doc.qt.io/qt-6/supported-platforms.html)：Qt 6.12 的系统支持范围；未来版本需重新核对。
- [PyInstaller 常见问题](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html)：运行库搜索与无控制台模式等注意事项。
- 本项目 `requirements-lock.txt`、`requirements-build.txt`、`build_portable.ps1`、`package_release.py` 为可执行的版本与修复依据。原工作目录 `.packaging/qa/exe_environment.json` 记录了成品 Qt 版本 6.12.0 和内置模块路径；该历史测试记录未作为源码运行依赖打包。
