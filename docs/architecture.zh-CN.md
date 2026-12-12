# Local Model Desk 架构演进记录

## 先解决什么

继续使用现有 PySide6 桌面程序，把模型操作与窗口分开。先用可重复测试保护模型切换、只读服务和 OpenCode 联动，再决定是否值得更换界面框架。当前改动保持单进程、现有配置路径与启动方式，不引入常驻服务或本机监听端口。

v1.1.0 已发布包的实测基线如下。各组件按 ZIP 内压缩后的字节数统计。

| 项目 | 完整 ZIP | 精简 ZIP |
|---|---:|---:|
| 下载 | 42.470 MiB | 29.143 MiB |
| 解压 | 103.720 MiB | 71.019 MiB |
| Qt 与 PySide，单列软件 OpenGL | 20.726 MiB | 17.019 MiB |
| 软件 OpenGL | 7.325 MiB | 0 |
| 其余运行文件 | 6.764 MiB | 6.713 MiB |
| 主程序 | 5.233 MiB | 5.232 MiB |
| 源码 | 0.112 MiB | 0.110 MiB |

精简后的 Qt 与 PySide 仍占下载量约 58%。拆分 Python 模块主要改善可测试性。比较框架时要用同一压缩格式，7z 的 20.914 MiB 单独记录，不能把压缩算法的收益归给代码变更。

### 无界面控制层样包

在 Windows 11 上用 Python 3.12.15、PyInstaller 6.22.3 打包 `source/probe_core.py`，得到 22 个文件，解压 21.184 MiB，Deflate 9 压缩后 7.918 MiB。打包后的程序成功读取内置模型目录并计算启动与卸载状态。检查运行时导入和分发文件均未发现 PySide6 或 Qt6。

样包只覆盖启动控制器的导入依赖和内置目录，缺少实际桌面、监控、功耗页和完整发行材料。这个数字用于识别依赖成本，不能当作完整产品的体积预测。若保留 Python 控制层并以 21.86 MiB 为目标，其他组件的初步预算约为 13.94 MiB，需以合并打包实测为准。

## 已落地的边界

```text
app.py  窗口、翻译、用户确认、分屏布局
  ├─ ui/       导航、命令、外观、轮询与通用控件
  ├─ services/settings.py  设置读写和配置恢复
  ├─ pages/    工作台、滚动布局、模型库、功耗、日志和设置
  ├─ monitor_ui.py  监控页与可见期间的轮询
  ├─ jobs.py    Qt 线程池、工作结果回传、过期回调清理
  ├─ launch.py  ServiceStatus → LaunchState → ActionAvailability → 控件可用性
  ├─ gpu_power.py → services/nvidia.py  驱动查询与功耗写入
  └─ launch.py  Deployment + Operation → 后台执行
                  └─ controller.py  校验服务身份，执行启动、预检、卸载和关闭
                       ├─ catalog.py  模型目录与配置
                       ├─ services/strata_cli.py、strata_health.py
                       ├─ services/opencode_process.py、opencode_config.py
                       └─ opencode_desktop.py  桌面端发现与 V2 后台服务
```

- 按钮规则只读取当前状态。缺失 CLI 时，启动入口可引导到设置。已加载的同一配置仍可联动 OpenCode。
- 在弹出确认框前记录部署路径、目标配置、当前服务配置和联动选项。工作线程使用这份快照。轮询结果可能在确认期间更新，执行时仍由控制器核对预期服务。
- 启动、预检、卸载、关闭桌面、全部关闭各有明确分支。未知命令直接报错。

## 外部服务与写入边界

| 模块 | 对外职责 | 关键限制 |
|---|---|---|
| `services/strata_health.py` | 直连本机健康接口，读取 JSON | 仅拒绝连接表示离线。HTTP 错误、超时、响应中断和解析异常均返回操作错误 |
| `services/strata_cli.py` | 查找命令与生效版本，校验参数，传递部署目录和输出 | 预检和停止命令默认限时 900 秒。模型启动沿用无限命令等待，命令返回后由控制器另行检查就绪状态 |
| `services/opencode_process.py` | 匹配桌面程序路径，正常关闭或在确认后强制关闭 | 不按进程名批量结束。是否卸载和何时再次确认由控制器决定 |
| `services/opencode_config.py` | 分别处理旧版和 V2 配置、插件文件 | 预览不写入。保留用户权限，旧版使用 reserved，V2 使用 buffer |
| `services/json_store.py` | JSON 读取及同目录临时文件替换 | 现有配置按原始字节备份。保存前发现其他修改则中止。单文件替换不提供跨文件事务或并发锁 |
| `services/nvidia.py` | 查找驱动工具，读取 CSV，调用 Windows 授权接口 | `gpu_power.py` 对照 UUID 和驱动范围检查目标，同值跳过写入，按 UUID 验证读回值 |

控制器保留现有调用入口和操作顺序。预检、关闭桌面或重启后台服务期间，服务可能改变，切换时需要重新确认。旧版桌面启动仍由控制器发起，V2 发现、启动与后台服务协调保留在 `opencode_desktop.py`。窗口继续负责操作确认和页面布局。

在仓库根目录运行 `python -m unittest discover -s source -p test_services.py`，使用模拟响应、临时文件和模拟显卡验证适配层。该套测试不会启动真实模型，也不会调用显卡驱动写入功耗。

## 状态与任务生命周期

1. 每次服务轮询完成后，由 `ServiceStatus.from_result` 解析服务身份、加载状态、只读原因、CLI、磁盘和桌面进程信息。查询失败或尚未完成时，不采信响应中夹带的旧模型信息。连接被拒绝、已卸载、查询失败和目录外模型有不同的操作权限。
2. 在切换模型选项、GPU 模式或主题时，窗口基于现有快照重新计算 `LaunchState`。仅在重新加载模型目录时，用原始响应重新匹配服务身份。执行前仍须核查服务身份，不能把快照当作写操作授权。
3. 每个窗口持有一个 `Jobs`。工作线程只发送令牌、日志和结果。Qt 主线程按令牌查找回调，先释放本次任务的键，再调用完成处理，允许立即重试。状态轮询使用 `status` 键去重。监控和功耗操作仍沿用各自的并发限制。
4. 开始模型操作或保存部署设置后，旧轮询令牌失效。失效只撤销回调，已经发出的系统调用可能继续运行。旧请求的成功、失败和日志都不能干扰新请求。
5. 执行模型操作和写入 GPU 功耗期间，窗口拒绝关闭。正常关闭时停止轮询，清理尚未运行的任务和所有回调。关闭后拒绝新任务。

回归测试见 `source/test_launch.py` 和 `source/test_window.py`。后者控制任务完成顺序，覆盖重复刷新、操作插入、切换路径、延迟失败及成功、失败重试、关闭后排队回调。原生界面验收另外验证真实线程池回调运行在 Qt 主线程。

## 页面边界与首次访问

`pages/base.py` 统一滚动容器、标题、主题和窄窗口边距。工作台的操作栏仍然在滚动区域之外。导航栈在初始化时为模型库、监控和功耗保留固定位置，首次访问时替换占位控件，之后复用原页面。使用 `Window.navigate` 进入页面，避免绕过首次创建逻辑。

| 页面 | 创建时机 | 持有的状态与职责 |
|---|---|---|
| 工作台 | 启动 | WorkbenchPage 组合模型选择、启动预览、会话和固定底栏 |
| 模型库 | 首次访问 | 根据可用宽度调整卡片，操作繁忙时禁止切换和重载，按模型键通知工作台 |
| 监控 | 首次访问 | 此时才导入 Rich 和监控组件。仅在可见且未暂停时轮询，前台 500 毫秒、后台 2 秒，切回时尊重手动暂停 |
| 显卡功耗 | 首次访问 | 展示读数、校验输入、请求确认。写入期间即使切走页面也保留关闭保护。启动时自动检测显卡数量仍独立执行 |
| 日志 | 启动 | 保留导航前的输出，最多 3000 行，支持复制、导出和清空显示 |
| 设置 | 启动 | 提供主题和 GPU 模式，路径草稿仅由保存部署设置提交 |

### 第四阶段本机对照

在同一 Python 环境中使用 Qt offscreen 和模拟数据，按前后版本交替启动独立进程。各预热一次，再各取五次中位数。创建 QApplication 并设置 Fusion 后开始计时，导入 app、创建并显示测试窗口、处理两次事件后结束第一段。随后直接导航到监控页并处理两次事件。

| 项目 | 第三阶段 | 第四阶段 |
|---|---:|---:|
| 源码工作台初始化 | 580.5 ms | 451.0 ms |
| 此时 QApplication.allWidgets() 数量 | 274 | 181 |
| 首次访问监控页 | 12.1 ms | 112.3 ms |

该实验说明部分工作延后到首次访问。结果未覆盖解释器、Qt 初始化、真实部署探测、EXE 冷启动或内存占用。窗口生命周期、重载、设置保存和日志导出由 `source/test_window.py` 覆盖。

## 第五阶段 · 工作台与 EXE 测量

`pages/home.py` 负责工作台组合、各栏尺寸、状态和主题。`pages/model_picker.py` 在批量恢复配置期间屏蔽中间信号，用户更改版本时在默认上下文更新后发出一次通知。`pages/preview.py` 在所选配置、模型规格和颜色不变时复用已有预算环，服务提示仍随轮询刷新。`pages/action_bar.py` 管理滚动区域外的操作栏，窄屏时缩短显示文字并保留完整的无障碍名称。窗口仍负责操作确认、任务管理和页面导航。

两份本地 Win11 x64 EXE 均加入相同的 `--benchmark` 入口，采用原生 Qt 和临时配置。基线为第四阶段源码重建，候选为第五阶段。各预热一次后交替测量五次，表中为中位数。父进程以 Windows 性能计数器记录启动时刻，子进程显示窗口、处理事件并确认窗口已暴露后记录终点。系统缓存保持热状态。未测量重启后的首次冷启动。

| 项目 | 拆分前 | 拆分后 |
|---|---:|---:|
| 启动至窗口显示 | 955.2 ms | 950.6 ms |
| 启动样本范围 | 862.6–1073.5 ms | 874.7–1204.4 ms |
| 工作台静置约 1.5 秒后的私有内存 | 84.62 MiB | 84.81 MiB |
| 同一时刻工作集 | 160.11 MiB | 160.45 MiB |
| 短时 CPU 占用，单逻辑核为 100% | 4.17% | 2.10% |
| 首次进入模型库 | 41.6 ms | 41.1 ms |
| 首次进入监控 | 59.5 ms | 52.9 ms |
| 首次进入功耗 / 日志 / 设置 | 11.9 / 7.5 / 15.0 ms | 10.9 / 7.7 / 13.1 ms |
| 六轮切页后的私有内存 | 95.50 MiB | 95.54 MiB |
| 第一轮及第六轮的控件数 | 274 / 274 | 274 / 274 |

主窗口从 1212 行缩至 851 行。启动耗时差异小于样本波动，未观察到显著的启动或内存收益。CPU 采样窗口很短，且模拟模式不执行真实轮询，不能据此推断长期 CPU 降幅。六轮后控件数相同，仅说明本次短测试未发现重复创建控件。各次的私有内存变化仍包含 Qt 缓存和分配器开销。

复核时选择两份已支持该入口的本地开发程序，输出文件需为新文件。各次原始记录包括启动耗时、页面访问耗时、CPU、工作集和私有内存。

```powershell
python tools/benchmark_windows.py validation/phase5-old/LocalModelDesk/LocalModelDesk.exe validation/phase5-new/LocalModelDesk/LocalModelDesk.exe validation/benchmark-repeat.json
```

## 第六阶段 · 轻量前端实验

仓库中的 WebView2 原型（`prototype/webview/README.md`） 独立于 Qt 启动器。无 Qt 的 Python 核心读取内置目录，将两组模型、六种构建、36 个版本与上下文组合以及每组的六种服务状态输出为一份只读 JSON。宿主通过 WebView2 单向传入数据，页面仅报告就绪。Python 进程随后退出。未接入真实模型、OpenCode、GPU 或外部网络接口。

| 测量项目 | 本机结果 |
|---|---:|
| 实验 ZIP / 解压文件 | 9.18 / 24.58 MiB |
| 页面就绪耗时中位数 | 770.6 ms |
| 仅宿主私有内存 | 25.00 MiB |
| 宿主及专用浏览器进程树私有内存 | 222.68 MiB，合计 7 个进程 |

使用系统现有 WebView2 Runtime 和 .NET Framework，ZIP 大小不计系统运行时或首次打开后创建的浏览器数据。实验程序的计时终点是页面接收模拟数据并完成两次动画帧回调，与 Qt 窗口暴露时刻不同。使用 `prototype/webview/measure.py` 预热一次、测量五次，页面就绪约 1.5 秒后按进程树汇总私有内存。已在解压版上验证 1000、640、410 像素宽度和 425 × 300 短窗口下模型切换、预算、警告、只读保护和底栏可见性。

**当前建议是保留 PySide6 正式界面。** WebView2 单页实验删去了大量正式功能，不能将其体积节省直接外推到完整产品。即使仅加载单页，专用进程树的私有内存也高于 Qt 多页启动器。后续优先评估 Qt 工作台的长期空闲开销、真实轮询和运行库组成，再决定是否值得继续扩展原型。

## v1.2.0 整合

桌面版继续使用 PySide6。WebView2 的宿主和前端只保留在仓库的 `prototype/` 目录。Windows 包不包含浏览器实验或实验运行时。

- `ui/navigation.py` 管理侧栏、稳定页码和窄窗口折叠。`ui/commands.py` 在打开面板时按当前模型和操作状态生成可用命令。
- `ui/appearance.py` 管理调色板与 Windows 标题栏。`services/settings.py` 校验和恢复模型选择，写入成功后窗口才采用新配置。
- `ui/polling.py` 统一窗口状态和定时器。服务前台每 8 秒读取，后台每 30 秒读取，最小化或隐藏时暂停。恢复时发起一次检查，已有任务时复用进行中的读取。窗口失焦后停止状态点动画。
- 服务回报先转换为 `ServiceStatus`，忽略不影响界面的原始字段。只改变剩余容量时仅更新磁盘读数，选择、主题和目录变化仍会重新渲染。
- 冻结程序保留 Rich 表格、面板和文本，移除未调用的 Markdown、代码高亮和增强异常格式化。应用仍通过 Python 标准库记录异常。若以后增加这些渲染功能，需要同时调整 `Build.ps1` 的排除项。

从 v1.1.0 到本次整合，`app.py` 从 1668 行缩至 714 行，`controller.py` 从 563 行缩至 368 行。逻辑转入页面、服务和状态模块。裁剪前后的 Windows 可执行文件分别约 5.65 和 3.50 MiB。

### 打包与复测

在 Git 工作区构建。源码和说明从 Git 已跟踪的路径读取当前工作副本。打包前核对构建环境与 `THIRD-PARTY.md`，准备对应的 `third-party-licenses` 目录，使用新的输出目录。

```powershell
.\source\Build.ps1 -Python python -Output dist\v120
python tools/package_windows.py dist/v120/LocalModelDesk third-party-licenses outputs
python source/package_slim.py outputs/LocalModelDesk-v1.2.0-win-x64.zip --seven-zip
```

加上 `--idle-benchmark validation/idle.json` 运行 EXE 可以测量长时间空闲。使用新文件名，保持测试窗口正常显示。测试用临时配置和固定的模拟服务，分别测量窗口可见与最小化各 65 秒，再记录恢复时的请求和六轮切页后的内存。可见时的轮询间隔由窗口焦点决定，CPU 百分比按一个逻辑处理器计算。

## 本地复核

在仓库根目录使用项目的 Python 3.12 环境执行。最后一条命令中的两个路径替换为实际发布包路径。

```powershell
python -m unittest discover -s source -p test_launch.py
python -m unittest discover -s source
python source/probe_core.py
python -m PyInstaller --onedir --noupx --distpath validation/core-probe/dist --workpath validation/core-probe/work --specpath validation/core-probe --add-data "$((Resolve-Path source/assets/models.json).Path);assets" source/probe_core.py
& .\validation\core-probe\dist\probe_core\probe_core.exe
$env:QT_QPA_PLATFORM = 'windows:dpiawareness=2'
python source/app.py --smoke-test validation/architecture-win
python source/package_size.py full.zip slim.zip
```

界面验收使用模拟数据。真实部署上的模型切换、显卡功耗写入和 OpenCode 启动需单独验证。
