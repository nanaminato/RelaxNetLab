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
        client.DefaultRequestHeaders.Add("X-Lab-Action", "cancel");
        using var response = args switch
        {
            ["local","list"] => await client.GetAsync("runs"),
            ["local","start",var scenario] => await client.PostAsJsonAsync("runs", new { scenarioId = scenario }),
            ["local","get",var key] when Guid.TryParse(key, out var id) => await client.GetAsync($"runs/{id}"),
            ["local","cancel",var key] when Guid.TryParse(key, out var id) => await client.PostAsync($"runs/{id}/cancel", null),
            _ => throw new ArgumentException("local list | local start <scenario> | local get <run-id> | local cancel <run-id>")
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
