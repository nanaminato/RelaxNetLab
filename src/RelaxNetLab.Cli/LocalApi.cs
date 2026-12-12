using System.Net.Http.Json;

internal static class LocalApi
{
    public static async Task<int> Execute(string[] args)
    {
        using var client = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
        {
            BaseAddress = new Uri("http://127.0.0.1:5187/api/v1/"),
            Timeout = TimeSpan.FromSeconds(5)
        };
        if (args[0] == "gateway")
        {
            var key = Environment.GetEnvironmentVariable("RELAXNETLAB_TOKEN") ??
                      Environment.GetEnvironmentVariable("RELAXNETLAB_READ_TOKEN");
            if (string.IsNullOrWhiteSpace(key)) throw new ArgumentException("Missing gateway token");
            client.DefaultRequestHeaders.Authorization = new("Bearer", key);
            client.BaseAddress = new Uri(client.BaseAddress!, "gateway/");
            args = ["local", .. args[1..]];
        }
        client.DefaultRequestHeaders.Add("X-Lab-Action", "cancel");
        using var response = args switch
        {
            ["local","list"] => await client.GetAsync("runs"),
            ["local","start",var scenario] => await client.PostAsJsonAsync("runs", new { scenarioId = scenario }),
            ["local","get",var key] when Guid.TryParse(key, out var id) => await client.GetAsync($"runs/{id}"),
            ["local","cancel",var key] when Guid.TryParse(key, out var id) => await client.PostAsync($"runs/{id}/cancel", null),
            _ => throw new ArgumentException("<local|gateway> list | start <scenario> | get <run-id> | cancel <run-id>")
        };
        string content = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
        {
            Console.Error.WriteLine($"{response.StatusCode}: {content}");
            return 1;
        }
        Console.WriteLine(content);
        return 0;
    }
}
