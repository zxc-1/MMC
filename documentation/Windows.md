# Windows x64 离线目录验证

在干净的公开分支源码副本中工作，使用已有的 Windows x64 便携运行环境作底包。底包目录应包含启动器及 `app/runtime`、`app/launcher`、`app/licenses`、`app/Runtime.txt`、`app/runtime-packages.json`、`app/runtime.sha256` 和 `app/verify_runtime.py`。先核对底包来源和校验值。准备环境和现场验收不创建发行版。

1. 在构建机上用 Python 3.12 下载原版 KST 桥接组件的对应版本。命令只下载 wheel。

   `python -m pip download --only-binary=:all: --platform win_amd64 --python-version 312 --implementation cp --abi cp312 --no-deps --dest wheels pythonnet==3.0.5 clr-loader==0.2.7.post0 cffi==1.17.1 pycparser==2.22`

2. 把 `BASE` 换成底包目录，使用不存在的目标路径。在仓库根目录运行 `python -B tools/stage_windows.py BASE wheels MMCS`。脚本核对底包运行库和四个 wheel 的 SHA-256，复制源码、界面、帮助及许可证，重新生成运行库清单。运行 `python -B MMCS/app/verify_runtime.py` 核对内容。源代码目录和底包保持独立。
3. Windows 10/11 x64 上运行 `MMCS\app\runtime\python.exe -B -c "import clr, pythonnet, clr_loader, cffi"`。使用无设备的测试账户启动 `MMCS\MMCS.exe` 验证模拟模式及本地帮助。在有 Kinesis 的实验机上另行验证序列号、平台、方向、启停和断线恢复，记录在 [现场验收表](Recipe-Runs.md)。
4. 仅在 PR 合并后，使用合并提交重新组装并核验。交付布局为 `MMCS.zip` 中的 `MMCS/MMCS.exe` 和 `MMCS/app`。

随附许可来自 [Python.NET 3.0.5](https://github.com/pythonnet/pythonnet/blob/v3.0.5/LICENSE) 和 [clr-loader 0.2.7](https://github.com/pythonnet/clr-loader/blob/v0.2.7/LICENSE)。cffi、pycparser 的许可随 wheel 保留。
