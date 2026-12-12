using System.Collections.Concurrent;

namespace RelaxNetLab.Core;

public sealed record TimelineEvent(int Sequence, int AtMs, string Kind, int LossPercent);
public sealed record Report(Guid RunId, Scenario Scenario, string Status, TimelineEvent[] Events)
{
    public string Mode => "simulation";
    public string Csv() => "run_id,mode,sequence,at_ms,kind,loss_percent\n" +
        string.Concat(Events.Select(e => $"{RunId},{Mode},{e.Sequence},{e.AtMs},{e.Kind},{e.LossPercent}\n"));
}

public sealed class Simulation
{
    private readonly ConcurrentDictionary<string, Guid> active = new();

    public Run Start(Scenario scenario)
    {
        scenario.Validate();
        var id = Guid.NewGuid();
        if (!active.TryAdd(scenario.Target, id))
            throw new InvalidOperationException("Target already in use");
        return new Run(id, scenario with { Stages = [.. scenario.Stages] },
            () => active.TryRemove(scenario.Target, out _));
    }
}

public sealed class Run
{
    private readonly Scenario scenario;
    private readonly Action release;
    private readonly Lock gate = new();
    private readonly List<TimelineEvent> events = [];
    private int started;
    private string status = "reserved";
    public Guid Id { get; }

    internal Run(Guid id, Scenario scenario, Action release)
    {
        Id = id;
        this.scenario = scenario;
        this.release = release;
    }

    public Report Snapshot()
    {
        lock (gate) return new(Id, scenario, status, [.. events]);
    }

    // Virtual time advances only after a stage finishes. The offline executor never touches an interface.
    public async Task<Report> ExecuteAsync(Func<int, CancellationToken, Task> wait, CancellationToken token)
    {
        if (Interlocked.Exchange(ref started, 1) != 0) throw new InvalidOperationException("Run already started");
        int now = 0;
        void Record(string kind, int loss = 0)
        {
            lock (gate)
            {
                status = kind;
                events.Add(new(events.Count + 1, now, kind, loss));
            }
        }

        string outcome = "failed";
        try
        {
            foreach (var stage in scenario.Stages)
            {
                token.ThrowIfCancellationRequested();
                Record("running", stage.LossPercent);
                await wait(stage.DurationMs, token);
                token.ThrowIfCancellationRequested();
                now += stage.DurationMs;
            }
            outcome = "completed";
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested)
        {
            outcome = "cancelled";
        }
        finally
        {
            Record("restored");
            Record(outcome);
            release();
        }
        return Snapshot();
    }
}
