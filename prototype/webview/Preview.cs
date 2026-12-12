// Local rendering experiment. The browser receives only a fixed read-only fixture.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

sealed class Preview : Form
{
    readonly WebView2 browser = new WebView2();
    readonly string mode, output;
    readonly TaskCompletionSource<bool> ready = new TaskCompletionSource<bool>();

    Preview(string[] args)
    {
        mode = args.Length == 2 ? args[0] : "";
        output = args.Length == 2 ? Path.GetFullPath(args[1]) : null;
        Text = "Local Model Desk   /   WebView2 实验版 · 模拟数据";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(15, 20, 30);
        browser.DefaultBackgroundColor = BackColor;
        browser.Dock = DockStyle.Fill;
        Controls.Add(browser);
        using (var graphics = CreateGraphics())
        {
            float scale = graphics.DpiX / 96f;
            MinimumSize = new Size((int)(390 * scale), (int)(340 * scale));
            var area = Screen.FromControl(this).WorkingArea;
            ClientSize = new Size(Math.Min((int)(1000 * scale), area.Width - 60),
                                  Math.Min((int)(700 * scale), area.Height - 100));
        }
        Shown += Start;
    }

    static string Resource(string name)
    {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (var reader = new StreamReader(stream)) return reader.ReadToEnd();
    }

    static string Snapshot()
    {
        var start = new ProcessStartInfo(Path.Combine(Application.StartupPath, "core", "probe_core.exe"), "--snapshot");
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.RedirectStandardOutput = true;
        using (var process = Process.Start(start))
        {
            string snapshot = process.StandardOutput.ReadToEnd();
            process.WaitForExit();
            if (process.ExitCode != 0 || String.IsNullOrWhiteSpace(snapshot))
                throw new InvalidOperationException("读取模拟模型目录失败。请保留完整的 core 目录。");
            return snapshot;
        }
    }

    async void Start(object sender, EventArgs args)
    {
        try
        {
            var data = Task.Run(new Func<string>(Snapshot));
            string folder = mode == "" ? Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.LocalApplicationData), "LocalModelDeskLab", "WebView2")
                : Path.Combine(Path.GetDirectoryName(output), "test-webview");
            var env = await CoreWebView2Environment.CreateAsync(null, folder);
            if (IsDisposed) return;
            await browser.EnsureCoreWebView2Async(env);
            var core = browser.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.NewWindowRequested += (s, e) => e.Handled = true;
            bool initial = true;
            core.NavigationStarting += (s, e) => {
                e.Cancel = !initial || !(e.Uri == "about:blank" || e.Uri.StartsWith("data:text/html", StringComparison.OrdinalIgnoreCase));
                initial = false;
            };
            string json = await data;
            core.NavigationCompleted += (s, e) => {
                if (e.IsSuccess) core.PostWebMessageAsJson(json);
                else ready.TrySetException(new InvalidOperationException(e.WebErrorStatus.ToString()));
            };
            core.WebMessageReceived += (s, e) => {
                if (e.WebMessageAsJson == "\"ready\"") ready.TrySetResult(true);
            };
            core.NavigateToString(Resource("workbench.html"));
            if (await Task.WhenAny(ready.Task, Task.Delay(12000)) != ready.Task)
                throw new TimeoutException("等待实验界面超时。");
            await ready.Task;
            if (mode == "--measure")
            {
                File.WriteAllText(output, Stopwatch.GetTimestamp() + " " + Stopwatch.Frequency + " " + core.BrowserProcessId);
                await Task.Delay(3300);
                Close();
            }
            else if (mode == "--check")
            {
                Directory.CreateDirectory(output);
                foreach (int width in new int[] { 1000, 640, 410, 425 })
                {
                    using (var g = CreateGraphics())
                        ClientSize = new Size((int)(width * g.DpiX / 96), (int)((width == 425 ? 300 : 700) * g.DpiY / 96));
                    await Task.Delay(200);
                    string result = await core.ExecuteScriptAsync(Resource("check.js"));
                    if (result != "true") throw new Exception("检查失败 " + width + " " + result);
                    await Task.Delay(120);
                    using (var file = File.Open(Path.Combine(output, width + ".png"), FileMode.CreateNew))
                        await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, file);
                }
                Close();
            }
        }
        catch (Exception ex)
        {
            if (IsDisposed) return;
            Environment.ExitCode = 1;
            if (mode != "") File.WriteAllText(output + ".error.txt", ex.ToString());
            else MessageBox.Show(this, ex.Message, "Local Model Desk · WebView2");
            Close();
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        if (args.Length != 0 && (args.Length != 2 || (args[0] != "--check" && args[0] != "--measure")))
        { Environment.ExitCode = 2; return; }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Preview(args));
    }
}
