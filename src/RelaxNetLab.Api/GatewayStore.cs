using Microsoft.Data.Sqlite;
using System.Text.Json;

internal record GatewayEvent(int Sequence, string Kind, int? AtMs = null, int? PlannedMs = null,
    double? TcpMs = null, double? UdpMs = null, int? LossPercent = null,
    Dictionary<string, long>? Counts = null, DateTimeOffset? ObservedUtc = null,
    double? BlockedMs = null, double? ExtraWaitMs = null, int? Retransmissions = null);

internal record GatewayRun(Guid RunId, string ScenarioId, DateTimeOffset Started, string Status,
    GatewayEvent[] Events, string Mode = "linux-isolated", RelaxNetLab.Core.Scenario? Plan = null)
{
    public GatewayRun Append(string kind, string status) => this with
    {
        Status = status, Events = [.. Events, new(Events.Length + 1, kind)]
    };

    public string Csv() =>
        "run_id,scenario,sequence,kind,applied_ms,planned_ms,tcp_ms,udp_ms,loss_percent,mode,observed_utc,blocked_ms,extra_wait_ms,retransmissions,counters\n" +
        string.Concat(Events.Select(e => FormattableString.Invariant(
            $"{RunId},{ScenarioId},{e.Sequence},{e.Kind},{e.AtMs},{e.PlannedMs},{e.TcpMs},{e.UdpMs},{e.LossPercent},{Mode},{e.ObservedUtc:O},{e.BlockedMs},{e.ExtraWaitMs},{e.Retransmissions},{string.Join("|", e.Counts?.Select(k => $"{k.Key}={k.Value}") ?? [])}\n")));
}

// Single writer: commit a complete immutable snapshot before publishing a notification.
internal sealed class GatewayStore
{
    private readonly string connection;

    public GatewayStore(string directory)
    {
        Directory.CreateDirectory(directory);
        connection = new SqliteConnectionStringBuilder { DataSource = Path.Combine(directory, "gateway.db") }.ToString();
        using var db = Open();
        using var cmd = db.CreateCommand();
        cmd.CommandText = "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, json TEXT NOT NULL)";
        cmd.ExecuteNonQuery();
        var previous = Latest().FirstOrDefault();
        if (previous?.Status is "running" or "cancelling")
            Save(previous.Append("cleanup-unconfirmed", "interrupted"));
    }

    private SqliteConnection Open()
    {
        var db = new SqliteConnection(connection);
        db.Open();
        return db;
    }

    public void Save(GatewayRun run)
    {
        using var db = Open();
        using var cmd = db.CreateCommand();
        cmd.CommandText = "INSERT INTO runs VALUES($id,$json) ON CONFLICT(id) DO UPDATE SET json=excluded.json";
        cmd.Parameters.AddWithValue("$id", run.RunId.ToString());
        cmd.Parameters.AddWithValue("$json", JsonSerializer.Serialize(run));
        cmd.ExecuteNonQuery();
    }

    public GatewayRun[] Latest(Guid? id = null)
    {
        using var db = Open();
        using var cmd = db.CreateCommand();
        cmd.CommandText = id is null ? "SELECT json FROM runs ORDER BY rowid DESC LIMIT 50" :
            "SELECT json FROM runs WHERE id=$id";
        if (id.HasValue) cmd.Parameters.AddWithValue("$id", id.ToString());
        using var reader = cmd.ExecuteReader();
        var runs = new List<GatewayRun>();
        while (reader.Read()) runs.Add(JsonSerializer.Deserialize<GatewayRun>(reader.GetString(0))!);
        return runs.ToArray();
    }
}
