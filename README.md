# DSOX4034A Trace Yellow Replacer

示波器黄色波形替换工具，使用 Python + PySide6 / Qt 6 开发，提供现代 Windows 桌面界面和命令行批处理。

**2.1.0 新增自动裁剪波形框**：在“处理方式”中选择“替换黄色并自动裁剪波形框”，即可逐张识别波形网格所在矩形并导出。也可以选择“仅自动裁剪波形框”保留原色。原有“仅替换黄色”模式保留完整截图。

此仓库只维护源码、测试、依赖清单与构建说明。EXE 由维护者单独通过 [GitHub Releases](https://github.com/epcellic/DSOX4034A-TraceYellow-Replacer/releases) 发布，不进入 Git 历史。

本目录包含当前现代界面版的完整应用源码：选色、路径选择、递归扫描、拖放、预览，以及针对该示波器黄色波形和同色标注的换色算法。默认目标颜色为 `#A8A209`。

## 文件说明

- `waveform_app.py`：程序入口与命令行参数。
- `waveform_ui.py`：Qt 6 页面式界面、选色窗口和后台任务。
- `recolor_waveforms.py`：黄色识别、抗锯齿边缘处理、图片扫描与导出。
- `plot_crop.py`：识别规则网格、定位绘图区、细化原图边缘及保守回退。
- `waveform_support.py`：启动支持和错误提示。
- `requirements.txt`：应用依赖清单。
- `requirements-lock.txt`：本次验证使用的依赖版本。
- `requirements-build.txt`：重新构建时使用的完整依赖清单。
- `build_portable.ps1`：生成图标、打包独立 EXE，并生成便携 ZIP。
- `package_release.py`：收集发行文件、源码和第三方许可证，并校验压缩包。
- `run_recolor.bat`：Windows 启动脚本。
- `使用说明.md`：软件功能和操作说明。
- `UI开发与Qt打包_复用提示词.md`：实际 UI 技术、Qt 版本、此次 DLL 故障原因和可复用的 AI 开发提示词。
- `tests/`：自动生成测试图片的算法、格式与界面验证脚本，不依赖原始示波器截图。
- `LICENSE`、`THIRD_PARTY_NOTICES.md`：应用开源许可及第三方依赖说明。

## 运行源码

建议使用 Windows 10 / 11 的 64 位 Python 3.12。获取仓库后，在仓库目录打开 PowerShell：

```powershell
git clone https://github.com/epcellic/DSOX4034A-TraceYellow-Replacer.git
cd DSOX4034A-TraceYellow-Replacer
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe waveform_app.py

# 指定输入、输出路径与颜色
.\.venv\Scripts\python.exe waveform_app.py "D:\示波器图片" --output-dir "D:\替换结果" --color "#A8A209"

# 直接批量处理，不打开界面
.\.venv\Scripts\python.exe waveform_app.py "D:\示波器图片" --output-dir "D:\替换结果" --color "#A8A209" --headless

# 换色并裁剪；不打开界面
.\.venv\Scripts\python.exe waveform_app.py "D:\示波器图片" --output-dir "D:\裁剪结果" --mode recolor-crop --headless

# 仅裁剪，保留原色；可增加 3 像素留边
.\.venv\Scripts\python.exe waveform_app.py "D:\示波器图片" --output-dir "D:\裁剪结果" --mode crop --crop-padding 3 --headless
```

输入可以是文件夹或单张图片。源码默认扫描本目录；建议通过参数或界面选择实际图片目录。

## 重新打包

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build_portable.ps1 -Python "$PWD\.venv\Scripts\python.exe"
```

构建完成后，本目录生成 `示波器黄色替换_v2.1.0.exe`、`示波器黄色替换_v2.1.0_便携版.zip` 和独立源码 ZIP。图标由脚本生成，不需要额外素材。构建过程中的中间文件位于 `.packaging`。

仓库不包含原始图片、图片处理结果、EXE、第三方库文件或历史构建缓存。运行源码时安装上述依赖；构建出的 EXE 会内置运行依赖。`.gitignore` 会排除构建产物。

## 验证

以下命令使用生成的测试图片，不读取个人文件。测试结果写入被 Git 忽略的 `.packaging/qa`：

```powershell
# 算法、主流图片格式、多帧图片、透明度及原图保留
.\.venv\Scripts\python.exe tests/verify_portable.py

# Qt 界面、拖放、选色和导出；1.5 / 2.0 可模拟不同缩放
.\.venv\Scripts\python.exe tests/verify_ui.py 1.0

# 构建 EXE 后，检查移动后的程序能否独立处理图片
.\.venv\Scripts\python.exe tests/verify_portable.py --exe

# 自动裁剪、不同分辨率、JPEG、透明度、多帧与失败回退
.\.venv\Scripts\python.exe tests/verify_crop.py

# 三种处理方式、裁剪预览和真实导出的一致性
.\.venv\Scripts\python.exe tests/verify_crop_ui.py 1.0

# 构建后的 EXE：裁剪、换色裁剪和未识别回退
.\.venv\Scripts\python.exe tests/verify_crop_portable.py
```

自动生成的测试图验证软件规则；实际示波器截图的效果可在批量处理前通过预览检查。

## 裁剪范围与限制

本功能针对该仪器的浅色网格绘图区，不要求所有图片使用相同坐标。识别同时检查矩形亮区、横纵规则网格和有色波形；大型白色面板不会单独触发裁剪。网格框内的刻度、文字和波形一并保留，框外通道标签与菜单会裁掉。

“裁剪留边”以原图像素计算，0 表示紧贴网格框；正值向四周扩展并自动限制在图片边界内。绿色框和暗色遮罩只用于原图预览，导出图片不包含这些辅助线。

未能可靠识别、只有空白网格、深色绘图区或存在多个相近绘图区时，程序保留完整图片并记录原因。在“换色并裁剪”模式中，识别失败时仍按整图执行原有换色。多帧图片逐帧判定；报告的 `crop_frames` 记录每帧坐标、输出尺寸与回退原因。默认处理方式为“仅换色”，选择裁剪模式后才改变图片尺寸。

## 开源许可

本项目应用源码采用 [MIT 许可证](LICENSE)。第三方依赖说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。通用图像换色工具独立维护于 [Image Color Replacer](https://github.com/epcellic/Image-Color-Replacer)。
