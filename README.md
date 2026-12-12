# Local Model Desk

[简体中文](docs/README.zh-CN.md) · [Windows downloads](https://github.com/uyujkk/LocalModelDesk/releases/latest) · [License](LICENSE)

Local Model Desk is a Windows launcher for local models on Strata: Qwen4-35B-A3B, Qwen3.8-Flash-Next and any model family you add to its catalog. It starts and unloads models on one or two GPUs, keeps the selected OpenCode model and context in sync, embeds Strata telemetry, and provides per-card NVIDIA power controls.

![Local Model Desk workbench with Qwen4-35B-A3B Balanced and a 128K context](docs/workbench.png)

*Workbench shown with a simulated local service.*

The interface is dark-first: glass panels over an aurora backdrop, a context ring that splits the window into usable input, compaction reserve and output, and live status chips. Press **Ctrl+K** anywhere for the command palette: jump to a page, pick a model, build or context, start, unload or switch theme by typing.

## Install and start

1. Use the Windows x64 portable ZIP for this build and check it against the accompanying SHA-256 file. GitHub's **Source code** links contain repository snapshots.
2. Extract the entire archive and run `LocalModelDesk.exe`. Keep its `_internal` directory alongside the executable. The ZIP includes the launcher's runtime, source, and documentation.
3. In **Settings**, select the existing Strata deployment root. The launcher uses the newest `terminal/<version>/bin/strata.cmd` (or the CLI you set in Settings), which hands over to the Control that `strata update` installed under `components/control/`, and the model data folder `models/`. Settings and Home show the active Control version. It finds OpenCode Desktop in the deployment or in the Windows installation. Enter the exact executable in Settings to override discovery. Strata, OpenCode, drivers and model weights are installed separately.
4. On **Home**, pick a model, a build and a context. **Check download** previews downloads and resource guidance. **Start model and open OpenCode** starts the local service and backs up the OpenCode configuration before updating it. With two NVIDIA GPUs, GPU 0 is the main card and GPU 1 the helper; **Settings → GPU mode** switches between Auto, Dual GPU and Single GPU.
5. To upgrade, close the old launcher and extract the new ZIP into a separate folder. Local Model Desk keeps its preferences in `%LOCALAPPDATA%\QwenDesk\Python\settings.json`. Save the interface language in **Settings** and reopen the app to apply it.

### Changes in v1.2.0

The workbench opens first. The catalog, monitor and GPU controls load when you visit them. The launcher checks service status every 8 seconds in the foreground and every 30 seconds while another window is active. The visible monitor updates every 0.5 or 2 seconds respectively.

Minimizing the launcher suspends periodic reads. Restoring it requests fresh status and preserves a manually paused monitor. A running model or launch operation continues while the window is minimized.

### Workbench controls

The bottom bar keeps the selected build, context, logs, download check and launch action visible as you scroll. **Model size** comes from the catalog. **Check download** shows the remaining download.

- **Link OpenCode** is on by default. Turn it off for **Start model only**. Launching or switching in this mode leaves OpenCode and its configuration alone. Switching can interrupt active requests. The launcher remembers this preference.
- If the running model already matches, you can open or sync OpenCode without reloading the model. **Use running profile** copies the active build, context and image setting back to the selection. It does not restart the service.
- When the status check fails or the service is outside the catalog, the launcher blocks model changes. Check **Logs** and refresh. If the service changes during confirmation, check its new status before trying again.
- Click **Save deployment settings** to apply path edits. Selecting a model or theme leaves unsaved paths alone. If automatic GPU detection fails, the launcher omits dual GPU roles. You can choose a mode in **Settings**.

### Windows 11 Snap Layouts

Press **Win+Z** or hover over the maximize button to choose a [Windows Snap Layout](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/ui/apply-snap-layout-menu). The minimum client area is 410 × 300 logical pixels. On narrow screens the sidebar collapses, controls wrap and the monitor switches to a vertical summary. Widen the window to restore the previous sidebar preference and the full dashboard.

[View the 640-pixel workbench with simulated service data](docs/snap-en.png)

## Models and the catalog

| Model | Builds | Contexts | Images | Strata |
|---|---|---|---|---|
| Qwen4-35B-A3B | Compact 11.49 GB · **Balanced 22.64 GB** · Ultra 28.08 GB · UD-Q4_K_XL 38.9 GB (GGUF, layer split on two cards) | 8K–1M (default 128K) | Vision shard, q4-lite engine 0.1.75+ | 0.2.26 or later |
| Qwen3.8-Flash-Next | IQ2_XS · IQ3_XXS | 32K–256K | CPU vision encoder | current deployments |

The **Models** page lists the catalog. The built-in entries live in `assets/models.json`. To add a model, or to change a built-in one, click **Edit custom catalog**: it opens `%LOCALAPPDATA%\QwenDesk\Python\models.json`, where each family entry replaces a built-in one with the same `key`. Click **Reload** afterwards.

```json
{
  "families": [
    {
      "key": "my-model", "title": "My Model", "strata_family": "my-family",
      "model_prefix": "my-model-", "contexts": [32768, 65536], "default_context": 65536,
      "builds": [{"name": "Q4", "arg": "q4", "download_gb": 18.2, "recommended": true}],
      "launch_extra": ["--parallel", "1"], "vision": "none"
    }
  ]
}
```

The served model ID is `model_prefix` plus the build's `arg` (`my-model-q4`), and it must match what Strata reports at `/health`. Values are limited to letters, digits and `._=-`. A Strata service whose model is not in the catalog is shown as **Outside catalog**; the desk never stops or replaces it.

## OpenCode Desktop 2

OpenCode Desktop 2.2.6 or later uses a separate configuration and session directory under `agent/opencode-v2/`. Local Model Desk opens the installed desktop directly, configures the selected Strata model, and loads its bundled `strata-charts` GUI plugin. If an OpenCode background service is already using another configuration, finish its active tasks and accept the restart prompt. On OpenCode 1.x the existing deployment launcher and configuration are still used.

Tested with OpenCode Desktop 2.2.7 and 2.5.1. After OpenCode updates itself it can reopen with its default settings instead of the ones under `agent/opencode-v2/`. Close it and start it again from Local Model Desk; accept the prompt to restart the background service if it appears.

Ask for an interactive chart in chat. The plugin renders a completed `strata-chart` block as a bar chart with a switch for each supplied metric. For example, ask it to chart two sample decode rates and VRAM values in `strata-chart` format. The plugin can be inspected under **Settings → Extensions → Plugins** in OpenCode Desktop.

## Context budgets

| Strata context | OpenCode input budget | Output cap | Default compaction reserve | Default compaction threshold |
|---|---:|---:|---:|---:|
| 32K | 28K | 4K | 2K | 26K |
| 64K | 56K | 8K | 4K | 52K |
| 128K | 112K | 16K | 8K | 104K |
| 256K | 224K | 32K | 16K | 208K |

K means 1,024 tokens. The threshold assumes automatic compaction is enabled and uses the default reserve. The output cap includes reasoning tokens. Available system memory and VRAM affect how much of the configured context you can use comfortably.

## Images, monitoring, and power

Enable image input on **Home**, check the download plan, and start or switch the model. First-time setup may download a vision encoder of about 0.9 GB. Open a new OpenCode chat and attach an image. The image tokens share the chosen context window with text. If attachment delivery fails, try the same picture in Strata's browser chat at `http://127.0.0.1:8080`.

The **Monitor** page shows prompt progress, output rate, GPU usage, and recent requests. **GPU Power** queries each card via the installed NVIDIA driver. Enter watts within its reported range, click **Apply**, and approve the Windows prompt when shown. The page reads the limit back after applying it. **Restore default** uses the driver's default for that card. Check the current limit again after a reboot or driver reload.

## Troubleshoot

- For missing Strata or OpenCode files, check the configured deployment root and paths above.
- The launcher uses port 8080. If a different service occupies it, stop that service from its original launcher.
- Check **Logs** for download and startup errors. On the same PC, query `http://127.0.0.1:8080/health` to check `model`, `max_context`, `loaded` and `images`.
- A vision setup can reuse the existing text weights. If the image state is off after launch, check the Strata log for the vision encoder.
- For power changes, check the driver's reported range and the administrator prompt. Driver and hardware support vary.

## Screenshots

### Model catalog

The catalog shows each build, its served model ID and available contexts. Qwen4 includes the Unsloth UD-Q4_K_XL GGUF build.

![Models page showing Qwen4-35B-A3B, including UD-Q4_K_XL, and Qwen3.8 Flash Next](docs/models.png)

### Embedded Strata monitor

Prompt progress, recent requests, and dual-GPU telemetry. The readings shown are simulated.

![Embedded Strata dashboard with simulated dual-GPU telemetry and prompt progress](docs/strata-monitor.png)

### GPU power limits

Per-card power draw, allowed limits, and restore controls. The readings shown are simulated.

![GPU Power page with simulated readings for two NVIDIA cards](docs/gpu-power.png)

### Settings

Strata installation path, appearance, and interface language.

![Settings page in dark mode](docs/settings.png)

## Build and test from source

Use Python 3.12 on Windows x64. Run these commands in PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r .\source\requirements.txt
& .\.venv\Scripts\python.exe .\source\app.py
& .\.venv\Scripts\python.exe -m unittest discover -s .\source
& .\.venv\Scripts\python.exe .\source\app.py --smoke-test .\validation
& .\source\Build.ps1 -Python .\.venv\Scripts\python.exe
```

The portable build is written to `dist/LocalModelDesk/`. The smoke test uses simulated GPU writes and service state.

## License

The application source is available under the [MIT license](LICENSE). The embedded Overview renderer retains the [original Strata notice](source/strata_overview/LICENSE.txt). See the [third-party notices](THIRD-PARTY.md) for the portable distribution.
