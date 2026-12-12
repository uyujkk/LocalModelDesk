# Local Model Desk · WebView2 工作台实验

此版本只演示模型选择、上下文预算和模拟服务状态。适用于已安装 Microsoft Edge WebView2 Runtime、.NET Framework 4.6.2 或更高版本的 Windows x64 环境。在本机验证使用的是 Windows 11、150% 缩放和系统安装的 WebView2。

## 打开与体验

完整解压，保持 core 子目录和所有 DLL 的相对位置，运行 LocalModelDeskLab.exe。第一次打开可能会创建独立的 WebView2 本地数据目录，位置为 %LOCALAPPDATA%\LocalModelDeskLab\WebView2。关闭窗口即可退出。

- 选择模型和量化版本，检查默认上下文。切到 8K 或 1M 可查看预算和模型提示。
- 右上角切换模拟服务状态。目录外、检查中和查询超时场景禁止模拟启动和卸载。
- 模拟启动后，开启联动开关可以预览复用模型时的 OpenCode 操作。切换模型、版本或上下文会重置场景。
- 缩窄窗口后，配置与预算区域可上下滚动。操作按钮保留在可见区域。

## 限制与边界

当前仅支持中文文本模型演示。无自定义目录、真实推理、图表监控、显卡管理或 OpenCode 写入。宿主只运行随包的 core/probe_core.exe --snapshot，读取内置目录和固定场景，Python 进程随后退出。页面只接收数据和报告就绪，不提供任意命令接口，不需要本地 HTTP 服务。实验页面内嵌在宿主中，不依赖外部网页资源。

本地实验包中包含 Python 3.12.15、psutil 7.2.2、PyInstaller 6.22.3 引导程序及 WebView2 SDK 1.0.3179.45 的加载组件。相应说明见第三方许可文件。浏览器运行时与 .NET Framework 由本机提供。

## 从源码验证

在源码仓库根目录，先准备项目 Python 环境和本地 NuGet 缓存中的 WebView2 SDK。构建脚本支持 -Sdk 指定本地 SDK 目录。默认输出位于 validation/webview-lab，第一次构建使用空目录。仅调整窗口与页面后可用 -HostOnly 重新编译宿主。

```powershell
.\prototype\webview\Build.ps1 -Python python
$exe = (Resolve-Path .\validation\webview-lab\LocalModelDeskLab\LocalModelDeskLab.exe).Path
& $exe --check validation\preview-check
python prototype/webview/measure.py $exe validation/preview-samples
```

检查和测量使用独立测试数据目录，输出路径每轮使用新名称。--check 在四种宽度下操作页面并截图，--measure 记录页面完成初次绘制时的 Windows 计时器以及浏览器进程号。测量脚本预热一次，再以五次独立启动记录就绪时间、进程数和进程树私有内存。
