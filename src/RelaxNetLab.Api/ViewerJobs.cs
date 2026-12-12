// The Windows helper is explicitly armed for a single run. No executable paths or
// connection parameters are accepted from HTTP.
internal record ViewerUpdate(string Kind, int? AtMs = null, Dictionary<string, long>? Counts = null);

internal sealed partial class GatewayWorker
{
    private TaskCompletionSource? viewerDone;
    private Guid? viewerClaim;
    private TaskCompletionSource? claimed;
    private static readonly HashSet<string> AllowedCounters = [
        "reconnects","port","tcpConnected","tcpUpBytes","tcpDownBytes","udpUp","udpDown","udpUpDropped",
        "udpDownDropped","frames","presentGap","receiveGap","afterRestore","fallback","returned","returnMs"
    ];

    private static bool HasEvidence(GatewayRun run)
    {
        var totals = run.Events.SingleOrDefault(e => e.Kind == "totals")?.Counts;
        var video = run.Events.SingleOrDefault(e => e.Kind == "viewer")?.Counts;
        if (totals == null || video == null ||
            !new[] { "tcpUpBytes", "tcpDownBytes", "udpUp", "udpDown" }.All(k => totals.GetValueOrDefault(k) > 0))
            return false;
        if (run.ScenarioId == "N11" && totals.GetValueOrDefault("udpUpDropped") + totals.GetValueOrDefault("udpDownDropped") == 0)
            return false;
        if (run.Mode == "viewer-udp" && video["fallback"] != 0) return false;
        return video["returned"] <= video["fallback"] && video["fallback"] <= 1 &&
            (video["returned"] == 1) == (video["returnMs"] > 0);
    }

    private IResult StartViewer(string scenario, string mode)
    {
        if (scenario is not ("N01" or "N11")) return Results.BadRequest();
        lock (gate)
        {
            if (active != null || stopping) return Results.Conflict();
            var run = new GatewayRun(Guid.NewGuid(), scenario, DateTimeOffset.UtcNow, "running", [], mode);
            Publish(run);
            viewerClaim = null;
            viewerDone = new(TaskCreationOptions.RunContinuationsAsynchronously);
            claimed = new(TaskCreationOptions.RunContinuationsAsynchronously);
            task = WatchViewer(run.RunId, claimed.Task, viewerDone.Task);
            return Results.Accepted($"/api/v1/gateway/runs/{run.RunId}", run);
        }
    }

    private async Task WatchViewer(Guid id, Task claim, Task done)
    {
        await Task.WhenAny(done, claim, Task.Delay(TimeSpan.FromSeconds(120)));
        lock (gate)
        {
            if (active?.RunId != id) return;
            if (viewerClaim == null)
            {
                FinishViewer("timeout", "failed");
                return;
            }
        }
        await Task.WhenAny(done, Task.Delay(TimeSpan.FromSeconds(75)));
        lock (gate)
        {
            if (active?.RunId == id && viewerDone != null)
                FinishViewer("timeout", "failed");
        }
    }

    private void FinishViewer(string kind, string status)
    {
        Publish(active!.Append(kind, status));
        active = null;
        viewerDone!.TrySetResult();
        viewerDone = null;
        claimed = null;
        viewerClaim = null;
    }

    public IResult ViewerUpdateFor(Guid id, Guid claim, ViewerUpdate update)
    {
        lock (gate)
        {
            if (viewerDone == null || active?.RunId != id || claim == Guid.Empty) return Results.NotFound();
            if (update.Kind == "claim")
            {
                if (viewerClaim != null || active.Status != "running") return Results.Conflict();
                viewerClaim = claim;
                claimed!.TrySetResult();
                Publish(active.Append("claimed", "running"));
                return Results.Ok();
            }
            if (viewerClaim != claim) return Results.Conflict();
            var events = active.Events;
            if (update.Kind is "failed" or "done" or "cancelled")
            {
                bool cancelled = active.Status == "cancelling";
                bool cleaned = events.Any(e => e.Kind == "totals");
                bool ok = update.Kind == "done" && cleaned && events.Count(e=>e.Kind=="stage")==3 &&
                    events.Any(e=>e.Kind=="port") && HasEvidence(active);
                FinishViewer(cleaned ? "cleanup" : "cleanup-unconfirmed",
                    cancelled && cleaned ? "cancelled" : ok ? "completed" : "failed");
                return Results.Ok();
            }
            var counts = update.Counts;
            if (counts == null || counts.Any(k => !AllowedCounters.Contains(k.Key) || k.Value < 0 || k.Value > 1L<<40))
                return Results.BadRequest();
            int stages = events.Count(e => e.Kind=="stage");
            bool totals = events.Any(e => e.Kind=="totals");
            bool valid = update.Kind switch
            {
                "stage" => !totals && stages < 3 && update.AtMs is >=0 and <=55000,
                "totals" => !totals && update.AtMs is >=0 and <=55000,
                "port" => !totals && stages > 0 && events.Count(e=>e.Kind=="port") < 2 &&
                    counts.GetValueOrDefault("port") is 48201 or 48202 or >=49152 and <=65535,
                "viewer" => totals && !events.Any(e=>e.Kind=="viewer") && counts.GetValueOrDefault("frames")>0 &&
                    new[]{"presentGap","receiveGap","afterRestore","fallback","returned","returnMs"}.All(counts.ContainsKey),
                _ => false
            };
            if (!valid) return Results.BadRequest();
            var sample = new GatewayEvent(events.Length+1,update.Kind,update.AtMs,
                LossPercent: update.Kind=="stage" && stages==1 && active.ScenarioId=="N11" ? 100 : 0,
                Counts:counts,ObservedUtc:DateTimeOffset.UtcNow);
            Publish(active with { Events = [..events, sample] });
            return Results.Ok();
        }
    }
}
