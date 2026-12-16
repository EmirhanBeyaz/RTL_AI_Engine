using System.Diagnostics;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

record EngineSettings(string Distro = "Ubuntu-24.04", string Root = "rtl-ai-engine", string? Profiles = null,
                      string State = ".local/state/rtl-ai-engine");

sealed class WslEngine : IAsyncDisposable
{
    readonly HttpClient http = new(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false })
        { Timeout = TimeSpan.FromSeconds(2) };
    readonly string token = Convert.ToHexString(RandomNumberGenerator.GetBytes(32)).ToLowerInvariant();
    Process? process;
    public string? Origin { get; private set; }
    public bool Running => process is { HasExited: false };

    static Process Launch(params string[] args)
    {
        var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "wsl.exe")) {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false), StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8
        };
        foreach (var arg in args) info.ArgumentList.Add(arg);
        return Process.Start(info) ?? throw new InvalidOperationException("Could not start WSL.");
    }

    static async Task<string> Check(params string[] args)
    {
        using var child = Launch(args);
        var output = child.StandardOutput.ReadToEndAsync();
        var errors = child.StandardError.ReadToEndAsync();
        try { await child.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(30)); }
        catch (TimeoutException) { if (!child.HasExited) child.Kill(); throw; }
        if (child.ExitCode != 0) throw new InvalidOperationException($"WSL check failed. {(await errors).Replace("\0", "").Trim()}");
        return (await output).Replace("\0", "").Trim('\uFEFF');
    }

    public async Task Start(EngineSettings settings)
    {
        if (string.IsNullOrWhiteSpace(settings.Distro) || string.IsNullOrWhiteSpace(settings.Root) ||
            string.IsNullOrWhiteSpace(settings.State)) throw new ArgumentException("Invalid desktop settings.");
        var distro = Regex.Escape(settings.Distro);
        var distributions = await Check("--list", "--verbose");
        if (!Regex.IsMatch(distributions, $@"(?m)^\s*\*?\s*{distro}\s+.+?\s+2\s*$"))
            throw new InvalidOperationException($"Set up WSL2 and the Ubuntu distribution '{settings.Distro}'.");
        var os = await Check("--distribution", settings.Distro, "--exec", "cat", "/etc/os-release");
        if (!Regex.IsMatch(os, @"(?m)^ID=ubuntu\r?$")) throw new InvalidOperationException("This package requires Ubuntu in WSL2.");
        var args = new List<string> { "--distribution", settings.Distro, "--cd", "~", "--exec", "bash", "--",
            settings.Root.TrimEnd('/') + "/desktop/desktop-backend", "--state-root", settings.State };
        if (settings.Profiles is not null) args.AddRange(["--profiles", settings.Profiles]);
        using (var doctor = JsonDocument.Parse((await Check(args.Append("--doctor").ToArray())).Trim()))
            if (!doctor.RootElement.TryGetProperty("status", out var flag) || flag.GetString() != "PASS")
                throw new InvalidOperationException("Install the required EDA tools in the configured Ubuntu project.");
        process = Launch(args.ToArray());
        _ = process.StandardError.ReadToEndAsync();
        await process.StandardInput.WriteLineAsync(token);
        await process.StandardInput.FlushAsync();
        using var ready = await Receive(40);
        if (ready.RootElement.GetProperty("event").GetString() != "ready" ||
            !ready.RootElement.GetProperty("port").TryGetInt32(out int port) || port is < 1 or > 65535)
            throw new InvalidOperationException("Invalid desktop readiness response.");
        Origin = $"http://127.0.0.1:{port}";
        var expected = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes("rtl-ai-engine/desktop/1:" + token)));
        var timeout = Stopwatch.StartNew();
        while (Running && timeout.Elapsed < TimeSpan.FromSeconds(12)) {
            try {
                using var identity = JsonDocument.Parse(await http.GetStringAsync(Origin + "/v1/desktop-identity"));
                var proof = identity.RootElement.GetProperty("identity").GetString();
                if (string.Equals(expected, proof, StringComparison.OrdinalIgnoreCase)) {
                    using var health = new HttpRequestMessage(HttpMethod.Get, Origin + "/v1/health");
                    health.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
                    using var response = await http.SendAsync(health);
                    if (response.IsSuccessStatusCode) {
                        using var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
                        if (body.RootElement.GetProperty("scope").GetString() == "api_ready" &&
                            body.RootElement.GetProperty("status").GetString() == "PASS") return;
                    }
                }
            } catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or JsonException or KeyNotFoundException) { }
            await Task.Delay(200);
        }
        throw new InvalidOperationException("WSL localhost readiness failed. Check loopback forwarding and port conflicts.");
    }

    public bool Workbench(string source) => Origin is not null &&
        (source == Origin + "/workbench/" || source.StartsWith(Origin + "/workbench/#", StringComparison.Ordinal));

    public bool IsDownload(string source) => Origin is not null &&
        Regex.IsMatch(source, $@"^blob:{Regex.Escape(Origin)}/[a-f0-9-]+\z");

    public string AttachScript() =>
        $"(() => {{ if (location.origin !== {JsonSerializer.Serialize(Origin)} || location.pathname !== '/workbench/' || " +
        "location.search || document.documentElement.dataset.desktopReady !== 'true') return false; " +
        $"window.dispatchEvent(new CustomEvent('rtl-engine-desktop-attach', {{detail: '{token}'}})); return true; }})()";

    async Task<JsonDocument> Receive(int seconds)
    {
        var line = await process!.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(seconds));
        if (line is null) throw new InvalidOperationException("The WSL engine stopped unexpectedly.");
        var reply = JsonDocument.Parse(line);
        if (reply.RootElement.GetProperty("event").GetString() != "error") return reply;
        var message = reply.RootElement.GetProperty("message").GetString();
        reply.Dispose();
        throw new InvalidOperationException(message);
    }

    public async Task<bool> RequestClose(bool cancel)
    {
        await process!.StandardInput.WriteLineAsync(cancel ? "cancel-and-stop" : "stop-if-idle");
        await process.StandardInput.FlushAsync();
        using var reply = await Receive(12);
        return reply.RootElement.GetProperty("event").GetString() switch {
            "stopping" => true, "busy" => false, _ => throw new InvalidOperationException("Invalid close response.")
        };
    }

    public async ValueTask DisposeAsync()
    {
        if (process is not null) {
            try { process.StandardInput.Close(); }
            catch (IOException) { }
            try { await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(14)); }
            catch (TimeoutException) { if (!process.HasExited) process.Kill(); }
            process.Dispose();
            process = null;
        }
        Origin = null;
        http.Dispose();
    }
}
