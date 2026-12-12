using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

namespace RelaxNetLab.Core;

public sealed record Stage(int DurationMs, int LossPercent)
{
    public int DelayMs { get; init; }
    public int JitterMs { get; init; }
    public int RateMbps { get; init; }
    public int BurstPackets { get; init; }
    public int QueuePackets { get; init; }

    [JsonIgnore]
    public bool Advanced => DelayMs != 0 || RateMbps != 0 || BurstPackets != 0 ||
        QueuePackets != 0 || LossPercent is > 0 and < 100;
}

public sealed record Scenario(int Version, string Id, string Name, string Target, string Protocol, Stage[] Stages)
{
    public static Scenario Load(string path)
    {
        if (new FileInfo(path).Length > 65536) throw new InvalidDataException("Scenario exceeds 64 KiB");
        var scenario = JsonSerializer.Deserialize<Scenario>(File.ReadAllBytes(path), new JsonSerializerOptions
        {
            PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
            RespectRequiredConstructorParameters = true,
            RespectNullableAnnotations = true,
            UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
            AllowDuplicateProperties = false
        }) ?? throw new InvalidDataException("Missing scenario");
        scenario.Validate();
        return scenario;
    }

    public static Scenario[] Catalog() =>
        Directory.GetFiles(Path.Combine(AppContext.BaseDirectory, "scenarios"), "*.json")
            .Select(Load).OrderBy(s => s.Id).ToArray();

    public void Validate()
    {
        if (Version != 1 || Id is null || !Regex.IsMatch(Id, @"\AN[0-9]{2}\z") ||
            string.IsNullOrWhiteSpace(Name) || Name.Length > 64 || Name.Any(char.IsControl))
            throw new InvalidDataException("Invalid v1 scenario header");
        if (Target is null || !Regex.IsMatch(Target, @"\A[a-z][a-z0-9-]{0,31}\z") ||
            Protocol is not ("all" or "udp" or "tcp"))
            throw new InvalidDataException("Expected a logical target and all, udp or tcp");
        if (Stages is not { Length: >= 1 and <= 100 } ||
            Stages.Any(s => s is null || s.DurationMs is < 1 or > 120000 || s.LossPercent is < 0 or > 100 ||
                s.DelayMs is < 0 or > 60 || s.JitterMs is < 0 or > 30 || s.JitterMs > s.DelayMs ||
                s.RateMbps is < 0 or > 100 || s.BurstPackets is < 0 or > 96 ||
                s.QueuePackets is < 0 or > 256 || Protocol == "tcp" && s.BurstPackets > 0) ||
            Stages.Sum(s => s.DurationMs) > 600000)
            throw new InvalidDataException("Invalid duration, stage count or loss percentage");
    }
}
