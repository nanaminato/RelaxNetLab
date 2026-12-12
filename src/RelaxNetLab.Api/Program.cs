using RelaxNetLab.Core;

const string origin = "http://127.0.0.1:5187";
var builder = WebApplication.CreateBuilder(new WebApplicationOptions
{
    Args = args, ContentRootPath = AppContext.BaseDirectory
});
builder.WebHost.UseUrls(origin);
var app = builder.Build();
var catalog = Scenario.Catalog();
var engine = new Simulation();
var gate = new Lock();
var history = new Dictionary<Guid, Session>();

app.Use(async (context, next) =>
{
    var request = context.Request;
    if (request.Host.Value != "127.0.0.1:5187" ||
        (request.Headers.ContainsKey("Origin") && request.Headers.Origin.ToString() != origin))
    {
        context.Response.StatusCode = 403;
        return;
    }
    context.Response.Headers.CacheControl = "no-store";
    context.Response.Headers["X-Frame-Options"] = "DENY";
    await next();
});
app.UseDefaultFiles();
app.UseStaticFiles();

var api = app.MapGroup("/api/v1");
api.MapGet("/scenarios", () => catalog);
api.MapGet("/runs", () =>
{
    lock (gate) return history.Values.Select(s => s.Run.Snapshot()).Reverse().ToArray();
});
api.MapPost("/runs", IResult (StartRequest request) =>
{
    var scenario = catalog.SingleOrDefault(s => s.Id == request.ScenarioId);
    if (scenario == null) return Results.BadRequest("Unknown scenario");
    lock (gate)
    {
        Run run;
        try { run = engine.Start(scenario); }
        catch (InvalidOperationException) { return Results.Conflict("Target already in use"); }
        if (history.Count == 50)
        {
            var expired = history.First(pair => pair.Value.Completion.IsCompleted);
            history.Remove(expired.Key);
            expired.Value.Stop.Dispose();
        }
        var stop = CancellationTokenSource.CreateLinkedTokenSource(app.Lifetime.ApplicationStopping);
        var task = run.ExecuteAsync((ms, ct) => Task.Delay(ms / 10, ct), stop.Token);
        history.Add(run.Id, new Session(run, stop, task));
        return Results.Accepted($"/api/v1/runs/{run.Id}", run.Snapshot());
    }
});
api.MapGet("/runs/{id:guid}", IResult (Guid id) =>
{
    lock (gate) return history.TryGetValue(id, out var s) ? Results.Ok(s.Run.Snapshot()) : Results.NotFound();
});
api.MapGet("/runs/{id:guid}.csv", IResult (Guid id) =>
{
    lock (gate) return history.TryGetValue(id, out var s) ? Results.Text(s.Run.Snapshot().Csv(), "text/csv") : Results.NotFound();
});
api.MapPost("/runs/{id:guid}/cancel", async Task<IResult> (Guid id, HttpRequest request) =>
{
    if (request.Headers["X-Lab-Action"] != "cancel") return Results.BadRequest();
    Session? session;
    lock (gate)
    {
        if (!history.TryGetValue(id, out session)) return Results.NotFound();
        session.Stop.Cancel();
    }
    return Results.Ok(await session.Completion);
});
app.Run();

record StartRequest(string ScenarioId);
record Session(Run Run, CancellationTokenSource Stop, Task<Report> Completion);
