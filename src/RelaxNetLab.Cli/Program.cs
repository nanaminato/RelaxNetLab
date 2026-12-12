using System.Text.Json;
using RelaxNetLab.Core;

try
{
    if (args is ["local" or "gateway", ..]) return await LocalApi.Execute(args);
    if (args is ["list"])
    {
        foreach (var item in Scenario.Catalog())
            Console.WriteLine($"{item.Id}  {item.Protocol,-4}  {item.Name}");
        return 0;
    }
    if (args.Length is < 2 or > 3 || args[0] is not ("run" or "validate"))
    {
        Console.Error.WriteLine("list | validate <file> | run <id|file> [report-directory]");
        return 2;
    }
    var scenario = Scenario.Catalog().FirstOrDefault(s => s.Id == args[1]) ?? Scenario.Load(args[1]);
    if (args[0] == "validate")
    {
        Console.WriteLine($"Valid {scenario.Id}, {scenario.Stages.Sum(s => s.DurationMs)} ms");
        return 0;
    }
    using var cancel = new CancellationTokenSource();
    Console.CancelKeyPress += (_, e) => { e.Cancel = true; cancel.Cancel(); };
    var run = new Simulation().Start(scenario);
    var report = await run.ExecuteAsync((_, _) => Task.CompletedTask, cancel.Token);
    var folder = Directory.CreateDirectory(Path.Combine(args.Length == 3 ? args[2] : "reports", run.Id.ToString()));
    var json = new JsonSerializerOptions(JsonSerializerDefaults.Web);
    File.WriteAllLines(Path.Combine(folder.FullName, "events.jsonl"), report.Events.Select(e => JsonSerializer.Serialize(e, json)));
    File.WriteAllText(Path.Combine(folder.FullName, "summary.csv"), report.Csv());
    File.WriteAllText(Path.Combine(folder.FullName, "run.json"), JsonSerializer.Serialize(report, json));
    Console.WriteLine($"Simulation {scenario.Id} {report.Status} | {folder.FullName}");
    return report.Status == "completed" ? 0 : 1;
}
catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException or InvalidDataException or ArgumentException or HttpRequestException or TaskCanceledException)
{
    Console.Error.WriteLine(error.Message);
    return 2;
}
