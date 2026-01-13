using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

namespace CliAgentCs;

public record ChatMessage(string role, string content);

public class OpenWebUIClient
{
    private readonly HttpClient _http;
    public string BaseUrl { get; }
    public string ApiKey { get; }
    public string Model { get; }

    private static readonly string[] Paths = new[]
    {
        "/api/v1/chat/completions",
        "/api/chat/completions"
    };

    public OpenWebUIClient(string? baseUrl = null, string? apiKey = null, string? model = null)
    {
        BaseUrl = (baseUrl ?? Environment.GetEnvironmentVariable("OPENWEBUI_URL") ?? "http://localhost:8181").TrimEnd('/');
        ApiKey = apiKey ?? Environment.GetEnvironmentVariable("OPENWEBUI_API_KEY") ?? throw new InvalidOperationException("OPENWEBUI_API_KEY is required");
        Model = model ?? Environment.GetEnvironmentVariable("OPENWEBUI_MODEL") ?? "gpt-4o-mini";

        _http = new HttpClient();
        _http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", ApiKey);
        _http.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
    }

    public async Task<string> ChatAsync(List<ChatMessage> messages, double temperature = 0.2, CancellationToken ct = default)
    {
        var payload = new
        {
            model = Model,
            messages = messages.Select(m => new { m.role, m.content }).ToList(),
            temperature,
            stream = false
        };
        var json = JsonSerializer.Serialize(payload);
        var content = new StringContent(json, Encoding.UTF8, "application/json");

        Exception? last = null;
        foreach (var path in Paths)
        {
            var url = BaseUrl + path;
            try
            {
                using var resp = await _http.PostAsync(url, content, ct);
                var body = await resp.Content.ReadAsStringAsync(ct);
                if (!resp.IsSuccessStatusCode)
                {
                    last = new InvalidOperationException($"{(int)resp.StatusCode} {resp.ReasonPhrase}: {Trunc(body)}");
                    continue;
                }
                using var doc = JsonDocument.Parse(body);
                if (doc.RootElement.TryGetProperty("choices", out var choices) && choices.ValueKind == JsonValueKind.Array && choices.GetArrayLength() > 0)
                {
                    var msg = choices[0].GetProperty("message");
                    return msg.GetProperty("content").GetString() ?? string.Empty;
                }
                if (doc.RootElement.TryGetProperty("message", out var message) && message.ValueKind == JsonValueKind.Object)
                {
                    if (message.TryGetProperty("content", out var c)) return c.GetString() ?? string.Empty;
                }
                if (doc.RootElement.TryGetProperty("content", out var contentEl))
                {
                    return contentEl.GetString() ?? string.Empty;
                }
                return string.Empty;
            }
            catch (Exception ex)
            {
                last = ex;
            }
        }
        throw new InvalidOperationException($"OpenWebUI chat failed: {last}");
    }

    private static string Trunc(string s, int max = 500) => s.Length <= max ? s : s[..max];
}
