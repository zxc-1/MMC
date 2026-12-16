# MMC 模块边界

产品入口是原 `mmc.py` 与 `ui/main_window.ui`。Windows 便携目录的单一入口为 `MMCS/MMCS.exe`，旁边是 `app`。启动、手动控制、配方和报告沿用同一个窗口和绘图区。

```mermaid
flowchart TD
    UI[原 Qt 主窗及页面] -->|配置与指令| App[Runtime / Operations]
    UI -->|启动与确认| Flow[Workflow]
    Flow --> Task[RunTask]
    Task --> Session[Session]
    Session -->|光路已确认| Recipe[RecipePort / SimulatedPort]
    UI -->|冻结扫描参数| Manual[ManualTask / StationTasks]
    Manual --> Commands[commands]
    Commands --> Engine[ScanEngine]
    Recipe --> Engine
    Engine -->|ScanPort| Ports[原驱动 / 核验机台 / 配方适配器]
    Ports --> Hardware[原控制器或独占串口 Bench]
    Ports --> Files[ScanOutput / ScanLog]
    Session --> RunFiles[原始曲线与 run.json]
    Task -->|独立进度快照| UI
    Manual -->|采样与提交事件| UI
    UI -->|响应信号| Guard[Heartbeat]
    Guard -->|取消| App
```

| 责任 | 代码位置 | 应保持的边界 |
| --- | --- | --- |
| 实例装配 | `utilities_qt/bootstrap.py` | 向核心传入机台工厂。导入核心不打开端口，不要求 Qt |
| 连接与机台 | `measurement/connection.py`、`station.py` | 自动连接仅检查已记住的机台。开环位置须人工核实。设备被占用时禁止换连接 |
| 控制权 | `measurement/operations.py`、`watchdog.py`、`tasks.py` | 同一工作区只有一个操作所有者。直接运动等到有效静止回报，超时后拒绝晚到心跳 |
| 命令与调度 | `measurement/commands.py`、`engine.py`、`scan_grid.py` | 文本和表单转换为不可变命令。整队预检通过后才执行。每条指令结束后检查取消，受监控队列还需一次新心跳 |
| 设备适配 | `measurement/acquisition.py`、`manual_control.py`、`recipe_scan.py` | 原手动轴、多探测器、已核验机台、实机与模拟配方均使用 ScanEngine。各自保留定位步骤、校准限制、读数和文件格式 |
| 配方执行 | `measurement/workflow.py`、`run_task.py`、`runner.py`、`optics.py` | Workflow 持有整个 Run 的操作权。每次确认后 RunTask 接管 Session，直到下次人工确认、暂停、复核、中断或故障。仅探测器转角变化时按既有规则自动采集背景光 |
| 数据 | `measurement/scan_output.py`、`manual_log.py`、`records.py` | 保存失败时禁止继续。手动数据提交后再通知显示。配方按采集编号区分尝试，复读和选用成功后才进入下一条 |
| 窗口 | `utilities_qt/scan.py`、`scan_events.py`、`recipe_ui.py`、`station_controls.py` | 采集参数在派发前读取。后台线程不读控件。配方定时器调用 poll 获取快照，不能靠刷新次数推进采集 |

## 启动起点确认

`utilities_qt/start_confirmation.py` 只展示本次连接的档案值，详情默认折叠。`Profiles.verify_start` 在检查通过后等待用户选择，并在交付结果前复核请求身份。设备线程在收到明确确认后重新检查状态。`test_start_confirmation.py`、`test_startup.py` 和 `test_entry.py` 覆盖界面交互、取消释放端口、首次连接与再次启动。

## RC12 逐项验收

| 原有问题 | 现在由谁负责 | 复核依据 |
| --- | --- | --- |
| 点击另存 CSV 会同步写盘 | 界面选择目标文件，`measurement/exports.py` 冻结记录并由后台线程依次写入。文件写入完成后才更新同一条原始记录。磁盘故障停止余下批次并回报路径 | `tests/test_save_worker.py` 用慢磁盘、选中行改变与写入失败复核 |
| 设备命令在 Qt 中按机型分发 | 装配阶段按连接绑定一个 `ControlPort`。移动、回零、单次扫描、队列和停止经过 `DeviceControl`。原驱动由 `DriverPort` 适配，机台由 `VerifiedPort` 适配 | `tests/test_control_boundary.py`、`test_profile_window.py`、`test_original_window.py` |
| 连接、运动状态和停止分发在窗口维护 | `ConnectionLifecycle` 持有预约和连接身份。失败重试之前先释放硬件，断开时先撤销控制权限。迟到的连接回调不能替换当前对象。`Runtime` 处理位置、回零完成及退出条件，`DeviceControl` 决定停止对象 | `tests/test_control_boundary.py`、`test_connection_lifecycle.py`、`test_ui_watchdog.py` |
| 绘图、表格和导航需要整扇主窗口 | `utilities_qt/view_bindings.py` 在装配时提取控件组与回调。表格直接通知绘图组件。导航和历史页借用同一张图，忙闲取自 Runtime | `tests/test_view_boundary.py`、`test_workbench.py`、`test_history_page.py` |

Designer 窗口仍负责界面装配、文件选择、提示、信号和兼容槽。两种设备适配器保留各自的硬件协议和运动约束。只有已核验机台可在确认开环起点后启用受控三轴。独立脚本仍可调用同步的 `save_once` 保存单个文件。桌面按钮与导出菜单均经过后台保存。以上是源码责任边界，实机项目见现场验收表。

## 线程和故障处理

桌面配方在 `Workflow(background=True)` 下运行。采集期间，只有后台任务操作 Session 和曲线文件。串口采集线程按采集编号传送读数，后台任务处理写入、同步、复读和状态转移。原主窗只读取已交付的进度。界面主动发出的停止通过事件通知工作线程，不等待正在进行的磁盘写入。

停止显示刷新与停止派发整个界面事件含义不同。单独停止配方显示刷新不会阻止文件提交。若主事件循环失去响应，原有 2 秒保护继续生效。实机接收完成事件后还要确认新心跳，防止在界面失联时推进到下一条。确认、暂停和复核期间没有运行中的采集监控。控制器真实停机时延须现场实测。

独立脚本仍可使用 Session 的分步接口。手动选择文件、配方编辑、历史查看和显式报告导出仍由用户操作触发。采集监控不能替代独立的现场停机设施。

## 复核方法

- `tests/test_engine.py` 用虚拟设备检查原队列、机台、模拟与实机配方进入公共执行器，并验证无效尾指令、通道和重复次数。
- `tests/test_run_worker.py` 不调用显示轮询，直接检查后台提交的记录、下一次人工确认、慢写盘、暂停、中止与错误交付。
- `tests/test_runtime.py` 检查操作互斥、静止确认、停止失败锁定与模块依赖。
- `tests/test_desktop_boundaries.py`、`test_profile_window.py` 和 `test_ui_watchdog.py` 使用原窗口、模拟轴和模拟串口验证交互及失联保护。

在源码根目录执行 `QT_QPA_PLATFORM=offscreen python3 -B -m unittest discover -s tests -p 'test_*.py'`。验证环境和现场步骤见 `Recipe-Runs.md`。

## 兼容原设备与文件

- `measurement/connection.py` 管理取消与释放。`drivers/lockin.py` 先查询选定端口的身份，再交给各型号驱动配置。SR810 自动增益等待有 30 秒上限，轮询期间响应取消。SR860 读取整个错误字节并检查返回值。异常中断当前采样，保留未完成文件，禁止作为成功数据发布。
- `utilities/ports_finder.py` 使用系统端口清单和 Kinesis 设备列表。枚举阶段不逐台打开设备。`drivers/tl_kst101.py` 按所选序列号连接并核对 Kinesis 平台设置。只有实际查询硬件才加载 `drivers/thorlabs_net.py`。非 Windows 环境和缺少桥接组件时仍可模拟运行。
- `measurement/scan_output.py` 统一横轴单位和固定位置读数序号。原手动 θ–2θ 扫描每个点只读取一次两轴位置，所有通道共享样品角。原手动 MP 792 的多轴共用串口和选轴状态，继续串行定位。并行定位使用经过现场核验的机台协议。
- `utilities_qt/help_view.py` 从应用目录加载本版操作说明和许可。原版 PDF 单独保留。配置读写在 `utilities/config.py`，与测量 CSV 分开。
