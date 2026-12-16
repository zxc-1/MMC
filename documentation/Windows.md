# Windows x64 离线目录验证

界面和图表使用随包提供的 Inter 4.1 与思源黑体 CN 2.005。无需安装系统字体；打包时保留完整 `fonts/ui` 目录及许可证。启动日志中的 `UI fonts` / `plot fonts` 应为 `Inter, Source Han Sans CN`。缺少或损坏字体时会记录具体文件及替代字体，不应再依赖 `MS Shell Dlg 2` 或 `Bahnschrift` 的系统别名。macOS 使用系统 SF 与苹方，Windows 包不包含苹果字体文件。

在干净的公开分支源码副本中工作，使用已有的 Windows x64 便携运行环境作底包。底包目录应包含启动器及 `app/runtime`、`app/launcher`、`app/licenses`、`app/Runtime.txt`、`app/runtime-packages.json`、`app/runtime.sha256` 和 `app/verify_runtime.py`。先核对底包来源和校验值。准备环境和现场验收不创建发行版。

1. 在构建机上用 Python 3.12 下载 [PyQt5 5.15.11](https://pypi.org/project/PyQt5/5.15.11/#files) 的 Windows x64 wheel。命令只下载文件。

   `python -m pip download --only-binary=:all: --platform win_amd64 --python-version 312 --implementation cp --abi abi3 --no-deps --dest wheels PyQt5==5.15.11`

   v0.9.8 底包中已包含四个 KST 桥接组件，脚本会核对版本和 SHA-256 后复用。使用缺少桥接组件的旧底包时，另行下载以下 wheel。

   `python -m pip download --only-binary=:all: --platform win_amd64 --python-version 312 --implementation cp --abi cp312 --no-deps --dest wheels pythonnet==3.0.5 clr-loader==0.2.7.post0 cffi==1.17.1 pycparser==2.22`

2. 把 `BASE` 换成解压后包含启动器的底包目录，使用不存在的目标路径。在仓库根目录运行 `python -B tools/stage_windows.py BASE wheels MMCS`。脚本核对底包运行库清单与所用 wheel 的 SHA-256，在临时副本中更新 PyQt5 的 QtCore、QtGui、QtWidgets、初始化文件、uic 和包元数据，保留 Qt5 与 PyQt5-sip。运行 `python -B MMCS/app/verify_runtime.py` 核对新清单。源代码目录和底包保持独立。

   v0.9.8 使用的 PyQt5 5.15.9 在 Windows 嵌入式 Python 3.12 导入绘图组件时可能出现 `0xC0000005`。在 Windows 上运行 `MMCS\app\runtime\python.exe -B -c "from PyQt5.QtCore import PYQT_VERSION_STR; from utilities_qt.plot import MplCanvas; print(PYQT_VERSION_STR)"`，确认正常退出并输出 `5.15.11`。
3. Windows 10/11 x64 上运行 `MMCS\app\runtime\python.exe -B -c "import clr, pythonnet, clr_loader, cffi"`。使用无设备的测试账户启动 `MMCS\MMCS.exe` 验证模拟模式及本地帮助。在有 Kinesis 的实验机上另行验证序列号、平台、方向、启停和断线恢复，记录在 [现场验收表](Recipe-Runs.md)。
4. 仅在 PR 合并后，使用合并提交重新组装并核验。交付布局为 `MMCS.zip` 中的 `MMCS/MMCS.exe` 和 `MMCS/app`。

随附许可来自 [Python.NET 3.0.5](https://github.com/pythonnet/pythonnet/blob/v3.0.5/LICENSE) 和 [clr-loader 0.2.7](https://github.com/pythonnet/clr-loader/blob/v0.2.7/LICENSE)。cffi、pycparser 的许可随 wheel 保留。

## 启动器与设备枚举修复（rc3）

用现有 Zig 和 Pillow 构建启动器：

`python tools/windows_launcher/build.py --zig /path/to/zig --icons res --output work/MMCS.exe`

组装时传入它，确保启动器与对应 C 源文件一起进入便携包：

`python -B tools/stage_windows.py BASE wheels MMCS --launcher work/MMCS.exe`

启动器使用隐藏控制台的 `python.exe -u -X utf8 -X faulthandler -B mmc.py`。Windows 设备枚举通过独立 Python 进程完成；Kinesis 或 SetupAPI 原生异常不得终止 GUI。启动失败、超时和无效返回都须显式报告；失败后暂停刷新，可由用户重试。KST 连接阶段仍需正常的 Kinesis / Python.NET 运行环境。

回归：`QT_QPA_PLATFORM=offscreen PYTHONPATH=.:tests python -B -m unittest test_native_discovery test_discovery_ui test_windows_stage test_entry test_startup`。原生 Windows 复测需包含 DLL 被锁定、Kinesis 不存在或损坏、正常串口、模拟扫描。Wine 故障注入证明了进程隔离的效果，但不能替代故障机器的具体 DLL 定位。
