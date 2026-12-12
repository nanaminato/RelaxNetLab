using System.Diagnostics;
using System.Text.Json;

internal sealed record HealthSnapshot(DateTimeOffset CheckedAt, JsonElement? Device);

internal sealed class GatewayHealth(string root)
{
    private readonly SemaphoreSlim gate = new(1);
    private HealthSnapshot? latest;

    public async Task<HealthSnapshot> Read(CancellationToken ct)
    {
        await gate.WaitAsync(ct);
        try
        {
            if (latest != null && DateTimeOffset.UtcNow - latest.CheckedAt < TimeSpan.FromSeconds(10))
                return latest;
            var start = new ProcessStartInfo("pwsh")
            {
                WorkingDirectory = root, RedirectStandardOutput = true, RedirectStandardError = true,
                UseShellExecute = false, CreateNoWindow = true,
                ArgumentList = { "-NoProfile", "-NonInteractive", "-File", Path.Combine(root,"scripts","health.ps1") }
            };
            if (OperatingSystem.IsLinux())
            {
                start.FileName = "/usr/bin/python3";
                start.ArgumentList.Clear();
                start.ArgumentList.Add("-I");
                start.ArgumentList.Add("/opt/relaxnetlab/agent/client.py");
                start.ArgumentList.Add("health");
                start.Environment.Remove("CREDENTIALS_DIRECTORY");
            }
            start.Environment.Remove("RELAXNETLAB_TOKEN");
            start.Environment.Remove("RELAXNETLAB_READ_TOKEN");
            using var child = new Process { StartInfo = start };
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            JsonElement? device = null;
            if (child.Start())
            {
                try
                {
                    var output = child.StandardOutput.ReadToEndAsync(timeout.Token);
                    var errors = child.StandardError.ReadToEndAsync(timeout.Token);
                    await child.WaitForExitAsync(timeout.Token);
                    await errors;
                    if (child.ExitCode == 0) device = JsonSerializer.Deserialize<JsonElement>(await output);
                }
                catch (OperationCanceledException) { if (!child.HasExited) child.Kill(true); }
                catch (JsonException) { /* Never forward unexpected script output. */ }
            }
            return latest = new(DateTimeOffset.UtcNow, device);
        }
        finally { gate.Release(); }
    }
}
