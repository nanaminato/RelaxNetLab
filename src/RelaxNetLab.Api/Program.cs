using RelaxNetLab.Core;

bool native = OperatingSystem.IsLinux() && Environment.GetEnvironmentVariable("RELAXNETLAB_NATIVE")=="1";
bool preview = !native && OperatingSystem.IsLinux() &&
    Environment.GetEnvironmentVariable("RELAXNETLAB_LAN_PREVIEW") == "1";
string authority = preview ? "192.168.1.4:5187" : "127.0.0.1:5187";
if (native) authority = "127.0.0.1:5188";
string origin = "http://" + authority;
string? external = native ? Environment.GetEnvironmentVariable("RELAXNETLAB_HTTPS_HOST") : null;
string? owner = native ? Environment.GetEnvironmentVariable("RELAXNETLAB_OWNER") : null;
var builder = WebApplication.CreateBuilder(new WebApplicationOptions
{
    Args = args, ContentRootPath = AppContext.BaseDirectory
});
builder.WebHost.UseUrls(origin);
var root = Environment.GetEnvironmentVariable("RELAXNETLAB_ROOT");
var token = Environment.GetEnvironmentVariable("RELAXNETLAB_TOKEN");
var readToken = Environment.GetEnvironmentVariable("RELAXNETLAB_READ_TOKEN");
if (native)
{
    root = "/var/lib/relaxnetlab";
    var credentials = Environment.GetEnvironmentVariable("CREDENTIALS_DIRECTORY")!;
    token = File.ReadAllText(Path.Combine(credentials,"operator")).Trim();
    readToken = File.ReadAllText(Path.Combine(credentials,"reader")).Trim();
    if (string.IsNullOrWhiteSpace(owner) || string.IsNullOrWhiteSpace(external) ||
        token.Length < 32 || readToken.Length < 32 || token == readToken)
        throw new InvalidOperationException("Invalid native gateway configuration");
}
bool gateway = native || !preview && root != null && Path.IsPathFullyQualified(root) && File.Exists(Path.Combine(root, ".gateway.local.xml"))
    && File.Exists(Path.Combine(root, "tests", "gateway.ps1")) && token is { Length: >= 32 };
if (gateway)
{
    builder.Services.AddSignalR();
    builder.Services.AddSingleton(new GatewayHealth(root!));
    builder.Services.AddSingleton(_ => new GatewayStore(Path.Combine(root!, "reports")));
    builder.Services.AddSingleton(sp => new GatewayWorker(root!, sp.GetRequiredService<GatewayStore>(),
        sp.GetRequiredService<Microsoft.AspNetCore.SignalR.IHubContext<GatewayHub>>(),
        sp.GetRequiredService<ILogger<GatewayWorker>>()));
    builder.Services.AddHostedService(sp => sp.GetRequiredService<GatewayWorker>());
}
var app = builder.Build();
var catalog = Scenario.Catalog();
var engine = new Simulation();
var gate = new Lock();
var history = new Dictionary<Guid, Session>();

app.Use(async (context, next) =>
{
    var request = context.Request;
    bool remote = native && request.Host.Value == external &&
        request.Headers["Tailscale-User-Login"].ToString() == owner;
    if ((preview && context.Connection.RemoteIpAddress?.ToString() != "192.168.1.2") ||
        (!remote && request.Host.Value != authority) ||
        (request.Headers.ContainsKey("Origin") && request.Headers.Origin.ToString() != (remote ? "https://" + external : origin)))
    {
        context.Response.StatusCode = 403;
        return;
    }
    if (gateway && request.Path.StartsWithSegments("/api/v1/gateway"))
    {
        bool Matches(string? key) => key is { Length: >= 32 } &&
            System.Security.Cryptography.CryptographicOperations.FixedTimeEquals(
                System.Text.Encoding.UTF8.GetBytes(request.Headers.Authorization.ToString()),
                System.Text.Encoding.UTF8.GetBytes($"Bearer {key}"));
        bool admin = Matches(token);
        if (!admin && !Matches(readToken))
        {
            context.Response.StatusCode = 401;
            return;
        }
        context.Items["gateway-admin"] = admin;
        if (!admin && !HttpMethods.IsGet(request.Method) && !request.Path.StartsWithSegments("/api/v1/gateway/events"))
        {
            context.Response.StatusCode = 403;
            return;
        }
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
api.MapPost("/runs", (StartRequest request) => StartSimulation(catalog.SingleOrDefault(s => s.Id == request.ScenarioId)));
api.MapPost("/preview", IResult (PreviewRequest request) =>
{
    if (request.Stages is not { Length: 3 } ||
        request.Stages.Any(s => s == null || s.DurationMs < 1000 || s.DurationMs % 1000 != 0))
        return Results.BadRequest();
    var plan = new Scenario(1, "N90", request.Name ?? "自定义预演", "lab-01", request.Protocol, request.Stages);
    try { plan.Validate(); }
    catch (InvalidDataException) { return Results.BadRequest(); }
    return StartSimulation(plan);
});

IResult StartSimulation(Scenario? scenario)
{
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
}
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
api.MapGet("/features", () => new { gateway, native });
if (gateway)
{
    var live = api.MapGroup("/gateway");
    live.MapPost("/runs/{id:guid}/viewer", (GatewayWorker worker, Guid id, ViewerUpdate update, HttpRequest request) =>
        worker.ViewerUpdateFor(id, Guid.TryParse(request.Headers["X-Viewer-Claim"], out var claim) ? claim : Guid.Empty, update));
    live.MapGet("/health", (GatewayHealth health, CancellationToken ct) => health.Read(ct));
    live.MapGet("/access", (HttpContext ctx) => new { execute = ctx.Items["gateway-admin"] });
    live.MapPost("/custom/{profile}", (GatewayWorker worker, Scenario plan, string profile) =>
        worker.Start("N90", profile, plan));
    live.MapPost("/custom", (GatewayWorker worker, Scenario plan) => worker.Start("N90", null, plan));
    live.MapGet("/runs", (GatewayStore store) => store.Latest());
    live.MapPost("/runs", (GatewayWorker worker, StartRequest request) => worker.Start(request.ScenarioId, request.Profile));
    live.MapGet("/runs/{id:guid}", IResult (GatewayStore store, Guid id) =>
        store.Latest(id).FirstOrDefault() is { } run ? Results.Ok(run) : Results.NotFound());
    live.MapGet("/runs/{id:guid}.csv", IResult (GatewayStore store, Guid id) =>
        store.Latest(id).FirstOrDefault() is { } run ? Results.Text(run.Csv(), "text/csv") : Results.NotFound());
    live.MapPost("/runs/{id:guid}/cancel", (GatewayWorker worker, Guid id) => worker.Cancel(id));
    app.MapHub<GatewayHub>("/api/v1/gateway/events", o =>
        o.Transports = Microsoft.AspNetCore.Http.Connections.HttpTransportType.LongPolling);
}
app.Run();

record PreviewRequest(string Protocol, Stage[] Stages, string? Name = null);
record StartRequest(string ScenarioId, string? Profile = null);
record Session(Run Run, CancellationTokenSource Stop, Task<Report> Completion);
