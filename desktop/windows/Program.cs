using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

static class Program
{
    [STAThread]
    static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new Workbench());
    }
}

sealed class Workbench : Form
{
    static readonly string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "RTL AI Engine");
    readonly Label status = new() { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleCenter, Font = new Font("Segoe UI", 13) };
    readonly ToolStripButton restart = new("Restart engine");
    readonly System.Windows.Forms.Timer watchdog = new() { Interval = 500 };
    WslEngine? engine;
    WebView2? view;
    bool busy, exiting;

    public Workbench()
    {
        Text = "RTL AI Engine";
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        ClientSize = new Size(1320, 850);
        MinimumSize = new Size(640, 440);
        var bar = new ToolStrip();
        bar.Items.Add(restart);
        Controls.Add(status);
        Controls.Add(bar);
        restart.Click += async (_, _) => await EndSession(true);
        Shown += async (_, _) => await StartEngine();
        FormClosing += async (_, e) => { if (!exiting) { e.Cancel = true; await EndSession(false); } };
        watchdog.Tick += (_, _) => {
            if (!busy && view is not null && engine is { Running: false }) {
                RemoveView();
                Status("The local engine stopped. Restart to recover the queue and saved projects.");
            }
        };
        watchdog.Start();
    }

    void Status(string text)
    {
        status.Text = text;
        status.BringToFront();
        Controls.OfType<ToolStrip>().Single().BringToFront();
    }

    async Task StartEngine()
    {
        busy = true;
        restart.Enabled = false;
        Status("RTL AI Engine\n\nChecking WebView2, WSL2 and the local EDA tools…");
        try {
            _ = CoreWebView2Environment.GetAvailableBrowserVersionString();
            var path = Path.Combine(data, "desktop.json");
            var settings = File.Exists(path) ? JsonSerializer.Deserialize<EngineSettings>(File.ReadAllText(path))
                ?? throw new InvalidOperationException("Invalid desktop.json") : new EngineSettings();
            engine = new WslEngine();
            await engine.Start(settings);
            var current = view = new WebView2 { Dock = DockStyle.Fill, Visible = false, AllowExternalDrop = false };
            Controls.Add(current);
            var environment = await CoreWebView2Environment.CreateAsync(userDataFolder: Path.Combine(data, "WebView2"));
            await current.EnsureCoreWebView2Async(environment);
            var browser = current.CoreWebView2;
            browser.Settings.AreDevToolsEnabled = false;
            browser.Settings.AreDefaultContextMenusEnabled = false;
            browser.Settings.AreBrowserAcceleratorKeysEnabled = false;
            browser.Settings.AreHostObjectsAllowed = false;
            browser.Settings.IsWebMessageEnabled = false;
            browser.Settings.IsPasswordAutosaveEnabled = false;
            browser.Settings.IsGeneralAutofillEnabled = false;
            browser.NavigationStarting += (_, e) => e.Cancel = engine is null || !engine.Workbench(e.Uri);
            browser.FrameNavigationStarting += (_, e) => e.Cancel = true;
            browser.NewWindowRequested += (_, e) => e.Handled = true;
            browser.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
            browser.DownloadStarting += SaveArtifact;
            browser.NavigationCompleted += async (_, e) => {
                if (!e.IsSuccess || engine is not { Running: true } || !engine.Workbench(current.Source.AbsoluteUri)) {
                    Status("The workbench could not load. Restart the local engine.");
                    return;
                }
                try {
                    for (var attempt = 0; attempt < 40 && view == current && engine is { Running: true }; attempt++) {
                        if (await browser.ExecuteScriptAsync(engine.AttachScript()) == "true") {
                            current.Visible = true;
                            current.BringToFront();
                            Controls.OfType<ToolStrip>().Single().BringToFront();
                            return;
                        }
                        await Task.Delay(200);
                    }
                    Status("The workbench could not connect. Restart the local engine.");
                } catch (InvalidOperationException) { Status("The workbench renderer stopped. Restart the local engine."); }
            };
            browser.ProcessFailed += (_, _) => Status("The workbench renderer stopped. Restart the local engine.");
            browser.Navigate(engine.Origin + "/workbench/");
        } catch (WebView2RuntimeNotFoundException) {
            Status("Install Microsoft Edge WebView2 Evergreen Runtime, then reopen RTL AI Engine.");
        } catch (Exception ex) {
            RemoveView();
            if (engine is not null) await engine.DisposeAsync();
            engine = null;
            Status($"The local engine could not start.\n{ex.Message}");
        } finally { busy = false; restart.Enabled = true; }
    }

    void SaveArtifact(object? sender, CoreWebView2DownloadStartingEventArgs e)
    {
        e.Handled = true;
        if (engine?.IsDownload(e.DownloadOperation.Uri) != true) { e.Cancel = true; return; }
        using var chooser = new SaveFileDialog { FileName = Path.GetFileName(e.ResultFilePath), OverwritePrompt = true,
            Title = "Save engine artifact" };
        using var deferral = e.GetDeferral();
        try {
            if (chooser.ShowDialog(this) == DialogResult.OK) e.ResultFilePath = chooser.FileName;
            else e.Cancel = true;
        } finally { deferral.Complete(); }
    }

    void RemoveView()
    {
        if (view is null) return;
        Controls.Remove(view);
        view.Dispose();
        view = null;
    }

    async Task EndSession(bool startAgain)
    {
        if (busy) return;
        busy = true;
        try {
            if (engine is { Running: true } && !await engine.RequestClose(false)) {
                var answer = MessageBox.Show(this, "Jobs are still active. Cancel queued and active jobs?\nSelect No to keep running.",
                    "RTL AI Engine", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2);
                if (answer != DialogResult.Yes) return;
                await engine.RequestClose(true);
            }
            RemoveView();
            Status("Closing the local engine…");
            if (engine is not null) await engine.DisposeAsync();
            engine = null;
            if (startAgain) await StartEngine();
            else { exiting = true; Close(); }
        } catch (Exception ex) { Status($"The engine did not confirm closing.\n{ex.Message}"); }
        finally { busy = false; }
    }
}
