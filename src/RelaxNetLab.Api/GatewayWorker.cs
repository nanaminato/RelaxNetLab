using System.Diagnostics;
using System.Text.Json;
using Microsoft.AspNetCore.SignalR;

internal sealed class GatewayHub : Hub { }

internal sealed partial class GatewayWorker(string root, GatewayStore store, IHubContext<GatewayHub> hub,
    ILogger<GatewayWorker> log) : IHostedService
{
    private readonly Lock gate = new();
    private GatewayRun? active;
    private Task? task;
    private bool stopping;
    private string Flag(Guid id) => Path.Combine(root, "reports", "control", $"{id}.cancel");

    public Task StartAsync(CancellationToken ct) => Task.CompletedTask;
    public async Task StopAsync(CancellationToken ct)
    {
        Task? pending;
        lock (gate)
        {
            stopping = true;
            if (active != null) Cancel(active.RunId);
            pending = task;
        }
        if (pending != null) await pending.WaitAsync(ct);
    }

    private void Publish(GatewayRun run)
    {
        store.Save(run);
        active = run;
        _ = NotifyAsync(run.RunId);
    }

    private async Task NotifyAsync(Guid id)
    {
        try { await hub.Clients.All.SendAsync("changed", id); }
        catch (Exception ex) { log.LogWarning(ex, "Snapshot notification failed"); }
    }

    public IResult Start(string scenario, string? profile, RelaxNetLab.Core.Scenario? plan = null)
    {
        if (plan == null && profile is "viewer-auto" or "viewer-udp") return StartViewer(scenario, profile);
        if (profile != null && (profile is not ("probe" or "desk" or "rdp") || (plan == null && scenario is not ("N01" or "N11"))))
            return Results.BadRequest();
        if (plan != null)
        {
            try { plan.Validate(); }
            catch (InvalidDataException) { return Results.BadRequest(); }
            if (profile != null && plan.Stages.Any(s => s.BurstPackets != 0))
                return Results.BadRequest();
            if (scenario != "N90" || plan.Id != scenario || plan.Target != "lab-01" ||
                plan.Stages.Length != 3 || plan.Stages.Sum(s => s.DurationMs) > 40000 ||
                plan.Stages.Any(s => s.DurationMs < 2000 || s.DurationMs % 1000 != 0 || s.Advanced && s.DurationMs < 3000))
                return Results.BadRequest();
            if (profile == "probe" && (plan.Stages[0].LossPercent != 0 || plan.Stages[2].LossPercent != 0 ||
                plan.Stages[1].LossPercent is not (0 or 100) || plan.Stages[1].DurationMs > 3000 ||
                plan.Stages[2].DurationMs < 3000))
                return Results.BadRequest();
        }
        else if (scenario is not ("N01" or "N10" or "N11" or "tcp-recovery")) return Results.BadRequest();
        lock (gate)
        {
            if (active != null || stopping) return Results.Conflict();
            var run = new GatewayRun(Guid.NewGuid(), scenario, DateTimeOffset.UtcNow, "running", [], profile == null ? "linux-isolated" : $"lan-{profile}", plan);
            Publish(run);
            task = Task.Run(() => Execute(run.RunId, scenario, profile, plan));
            return Results.Accepted($"/api/v1/gateway/runs/{run.RunId}", run);
        }
    }

    public IResult Cancel(Guid id)
    {
        lock (gate)
        {
            if (active?.RunId != id) return Results.NotFound();
            if (active.Status != "cancelling")
            {
                if (viewerDone != null)
                {
                    if (viewerClaim == null) FinishViewer("not-started", "cancelled");
                    else Publish(active.Append("cancel-requested", "cancelling"));
                    return Results.Accepted();
                }
                Directory.CreateDirectory(Path.GetDirectoryName(Flag(id))!);
                File.WriteAllText(Flag(id), "");
                Publish(active.Append("cancel-requested", "cancelling"));
            }
            return Results.Accepted(value: active);
        }
    }

    private async Task Execute(Guid id, string scenario, string? profile, RelaxNetLab.Core.Scenario? plan)
    {
        var start = new ProcessStartInfo("pwsh")
        {
            WorkingDirectory = root, RedirectStandardOutput = true, RedirectStandardError = true,
            UseShellExecute = false, CreateNoWindow = true,
            ArgumentList = { "-NoProfile", "-NonInteractive", "-File" }
        };
        if (profile == null)
            start.ArgumentList.Add(Path.Combine(root, "tests", "gateway.ps1"));
        else
        {
            start.ArgumentList.Add(Path.Combine(root, "scripts", "lan.ps1"));
            start.ArgumentList.Add("-ProfileName");
            start.ArgumentList.Add(profile);
            start.ArgumentList.Add("-Scenario");
        }
        start.ArgumentList.Add(scenario);
        if (OperatingSystem.IsLinux())
        {
            start.FileName = "/usr/bin/python3";
            start.ArgumentList.Clear();
            start.ArgumentList.Add("-I");
            start.ArgumentList.Add("/opt/relaxnetlab/agent/client.py");
            start.ArgumentList.Add(scenario);
            if (profile != null) start.ArgumentList.Add(profile);
            start.Environment.Remove("CREDENTIALS_DIRECTORY");
        }
        if (plan != null)
            start.Environment["RELAXNETLAB_PLAN"] = JsonSerializer.Serialize(
                plan with { Name = "custom" }, JsonSerializerOptions.Web);
        start.Environment.Remove("RELAXNETLAB_TOKEN");
        start.Environment.Remove("RELAXNETLAB_READ_TOKEN");
        start.Environment["RELAXNETLAB_RUN_ID"] = id.ToString();
        using var child = new Process { StartInfo = start };
        using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(85));
        bool started = false, cleaned = false, cancelled = false;
        int baselines = 0, stages = 0;
        string outcome = "failed";
        try
        {
            started = child.Start();
            var errors = child.StandardError.ReadToEndAsync(deadline.Token);
            while (await child.StandardOutput.ReadLineAsync(deadline.Token) is { } line)
            {
                if (!line.StartsWith('{')) continue;
                using var doc = JsonDocument.Parse(line);
                var msg = doc.RootElement;
                if (msg.TryGetProperty("cleanup", out var ok)) { cleaned = ok.GetBoolean(); continue; }
                if (msg.TryGetProperty("cancelled", out var stop)) { cancelled = stop.GetBoolean(); continue; }
                lock (gate)
                {
                    var run = active!;
                    int seq = run.Events.Length + 1;
                    GatewayEvent sample;
                    if (profile != null)
                    {
                        var kind = msg.GetProperty("kind").GetString();
                        if (msg.GetProperty("profile").GetString() != profile ||
                            msg.GetProperty("scenario").GetString() != scenario ||
                            kind is not ("stage" or "cleanup") || cleaned)
                            throw new InvalidDataException("Unexpected relay event");
                        cleaned = kind == "cleanup";
                        if (!cleaned) stages++;
                        sample = new(seq, cleaned ? "totals" : "stage", msg.GetProperty("ms").GetInt32(),
                            LossPercent: msg.GetProperty("lossPercent").GetInt32(),
                            Counts: msg.GetProperty("counts").Deserialize<Dictionary<string, long>>(),
                            ObservedUtc: DateTimeOffset.UtcNow);
                    }
                    else if (scenario == "tcp-recovery" && msg.TryGetProperty("extra_wait_ms", out var wait))
                    {
                        int planned = msg.GetProperty("planned_ms").GetInt32();
                        if (planned != (++stages * 2 - 1) * 1000)
                            throw new InvalidDataException("Unexpected TCP interval");
                        sample = new(seq, "tcp-recovery", PlannedMs: planned,
                            TcpMs: msg.GetProperty("echo_ms").GetDouble(),
                            UdpMs: msg.GetProperty("udp_ms").GetDouble(),
                            BlockedMs: msg.GetProperty("blocked_ms").GetDouble(),
                            ExtraWaitMs: wait.GetDouble(),
                            Retransmissions: msg.GetProperty("retransmissions").GetInt32());
                    }
                    else if (msg.TryGetProperty("baseline_ms", out var baseline))
                    {
                        sample = new(seq, ++baselines == 1 ? "baseline" : "restored",
                            TcpMs: baseline.GetProperty("tcp").GetDouble(), UdpMs: baseline.GetProperty("udp").GetDouble());
                    }
                    else
                    {
                        if (msg.GetProperty("scenario").GetString() != scenario ||
                            msg.GetProperty("sequence").GetInt32() != ++stages)
                            throw new InvalidDataException("Unexpected stage");
                        var echo = msg.GetProperty("echo_ms");
                        sample = new(seq, "stage", msg.GetProperty("applied_ms").GetInt32(),
                            msg.GetProperty("planned_ms").GetInt32(), echo.GetProperty("tcp").Deserialize<double?>(),
                            echo.GetProperty("udp").Deserialize<double?>(), msg.GetProperty("loss_percent").GetInt32(),
                            Counts: msg.TryGetProperty("counts", out var stats)
                                ? stats.Deserialize<Dictionary<string,long>>() : null);
                    }
                    Publish(run with { Events = [.. run.Events, sample] });
                }
            }
            await child.WaitForExitAsync(deadline.Token);
            await errors;
            if (child.ExitCode == 0 && cleaned && (profile != null || baselines == 2) && (cancelled || stages == 3))
                outcome = cancelled ? "cancelled" : "completed";
        }
        catch (Exception error)
        {
            log.LogWarning("Gateway run {Id} failed ({ErrorType})", id, error.GetType().Name);
        }
        finally
        {
            if (started && !child.HasExited) child.Kill(entireProcessTree: true);
            lock (gate)
            {
                var final = active!.Append(cleaned ? "cleanup" : "cleanup-unconfirmed", outcome);
                Publish(final);
                active = null;
                File.Delete(Flag(id));
            }
        }
    }
}
