using RelaxNetLab.Core;

int checks = 0;
void Check(bool value)
{
    if (!value) throw new Exception($"Check {checks + 1} failed");
    checks++;
}

var engine = new Simulation();
var catalog = Scenario.Catalog();
Check(catalog.Select(s => s.Id).SequenceEqual(["N01", "N10", "N11"]));
foreach (var s in catalog)
{
    var result = await engine.Start(s).ExecuteAsync((_, _) => Task.CompletedTask, default);
    Check(result.Events.Select(e => e.AtMs).SequenceEqual([0, 12000, 15000, 35000, 35000]));
    Check(result.Events.Select(e => e.Sequence).SequenceEqual([1, 2, 3, 4, 5]));
    Check(result.Events[1].LossPercent == (s.Id == "N01" ? 0 : 100));
    Check(s.Protocol == (s.Id == "N11" ? "udp" : "all"));
    Check(result.Status == "completed" && result.Csv().Contains("simulation,4,35000,restored,0"));
}
var sample = catalog[0];
foreach (var stage in new Stage[] {
    new(3000, 20) { JitterMs = 5 },
    new(3000, 10) { DelayMs = 61 },
    new(3000, 0) { RateMbps = 101 },
    new(3000, 0) { QueuePackets = 257 },
    new(3000, 0) { BurstPackets = 97 }
})
{
    try { (sample with { Stages = [stage] }).Validate(); Check(false); }
    catch (InvalidDataException) { Check(true); }
}
foreach (var invalid in new[] { sample with { Version = 2 }, sample with { Target = "*" },
    sample with { Stages = [] }, sample with { Stages = [new(0, 10)] },
    sample with { Stages = [new(1, 101)] }, sample with { Protocol = "any" },
    sample with { Stages = Enumerable.Repeat(new Stage(120000, 0), 6).ToArray() } })
{
    try { engine.Start(invalid); Check(false); }
    catch (InvalidDataException) { Check(true); }
}
var first = engine.Start(sample);
try { engine.Start(catalog[2]); Check(false); }
catch (InvalidOperationException) { Check(true); }
using var stop = new CancellationTokenSource();
var cancelled = await first.ExecuteAsync((_, _) => { stop.Cancel(); return Task.CompletedTask; }, stop.Token);
Check(cancelled.Status == "cancelled" && cancelled.Events[^2].Kind == "restored");
var failure = engine.Start(sample);
try { await failure.ExecuteAsync((_, _) => throw new IOException(), default); Check(false); }
catch (IOException) { Check(failure.Snapshot().Status == "failed" && failure.Snapshot().Events[^2].Kind == "restored"); }
Check((await engine.Start(sample).ExecuteAsync((_, _) => Task.CompletedTask, default)).Status == "completed");
Console.WriteLine($"PASS {checks} offline checks");
