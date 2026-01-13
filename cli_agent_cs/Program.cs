using System.Text.Json;
using CliAgentCs;
using CliAgentCs.Tools;

static class Program
{
    private const string SystemPrompt = "You are a concise CLI agent. You can use tools to help the user.\n" +
                                        "Available tools: shell.\n" +
                                        "When you need to use a tool, respond ONLY with a single-line JSON object: {\"tool\":\"<tool_name>\",\"input\":\"<input>\"}.\n" +
                                        "Do not include code fences or commentary in tool calls. For normal replies, answer in concise text.";

    private static async Task<int> Main(string[] args)
    {
        // Load .env from current or parent directories (best-effort)
        TryLoadDotEnv();

        if (args.Length == 0) return PrintHelp();
        var cmd = args[0].ToLowerInvariant();
        var (baseUrl, apiKey, model, temperature) = ParseOptions(args);
        var client = new OpenWebUIClient(baseUrl, apiKey, model);

        switch (cmd)
        {
            case "chat":
                await ChatAsync(client, temperature);
                return 0;
            case "ask":
                var question = string.Join(" ", args.Skip(1).Where(a => !a.StartsWith("--")));
                if (string.IsNullOrWhiteSpace(question))
                {
                    Console.Error.WriteLine("Usage: dotnet run -- ask \"your question\"");
                    return 2;
                }
                await AskAsync(client, question, temperature);
                return 0;
            case "--help":
            case "-h":
            default:
                return PrintHelp();
        }
    }

    private static async Task ChatAsync(OpenWebUIClient client, double temperature)
    {
        Console.WriteLine("Interactive mode. Type 'exit' to quit.\n");
        var messages = new List<ChatMessage> { new("system", SystemPrompt) };
        while (true)
        {
            Console.ForegroundColor = ConsoleColor.Cyan;
            Console.Write("You> ");
            Console.ResetColor();
            var user = Console.ReadLine();
            if (user is null || user.Trim().ToLowerInvariant() is "exit" or "quit") break;
            messages.Add(new("user", user));

            while (true)
            {
                var reply = await client.ChatAsync(messages, temperature);
                if (TryParseTool(reply, out var toolName, out var toolInput))
                {
                    // Show tool call to user
                    Console.ForegroundColor = ConsoleColor.Yellow;
                    Console.WriteLine($"\n[Tool Call: {toolName}]");
                    Console.ResetColor();
                    
                    var observation = RunTool(toolName!, toolInput!);
                    
                    // Show observation to user
                    Console.ForegroundColor = ConsoleColor.Cyan;
                    Console.WriteLine($"[Observation: {observation}]");
                    Console.ResetColor();
                    
                    messages.Add(new("assistant", reply));
                    messages.Add(new("user", $"Observation: {observation}"));
                    continue; // continue reasoning with observation
                }
                messages.Add(new("assistant", reply));
                Console.ForegroundColor = ConsoleColor.Green;
                Console.WriteLine("\nAssistant> " + reply + "\n");
                Console.ResetColor();
                break;
            }
        }
    }

    private static async Task AskAsync(OpenWebUIClient client, string question, double temperature)
    {
        var messages = new List<ChatMessage>
        {
            new("system", SystemPrompt),
            new("user", question)
        };
        var reply = await client.ChatAsync(messages, temperature);
        if (TryParseTool(reply, out var toolName, out var toolInput) && toolName == "shell")
        {
            var observation = RunTool(toolName!, toolInput!);
            messages.Add(new("assistant", reply));
            messages.Add(new("user", $"Observation: {observation}"));
            var final = await client.ChatAsync(messages, temperature);
            Console.WriteLine(final);
            return;
        }
        Console.WriteLine(reply);
    }

    private static bool TryParseTool(string reply, out string? toolName, out string? toolInput)
    {
        toolName = null; toolInput = null;
        var trimmed = reply.Trim();
        if (!(trimmed.StartsWith("{") && trimmed.EndsWith("}"))) return false;
        try
        {
            using var doc = JsonDocument.Parse(trimmed);
            if (!doc.RootElement.TryGetProperty("tool", out var t)) return false;
            toolName = t.GetString();
            doc.RootElement.TryGetProperty("input", out var i);
            toolInput = i.GetString() ?? string.Empty;
            return !string.IsNullOrWhiteSpace(toolName);
        }
        catch
        {
            return false;
        }
    }

    private static string RunTool(string toolName, string input)
    {
        return toolName switch
        {
            "shell" => JsonSerializer.Serialize(ShellTool.Run(input)),
            _ => JsonSerializer.Serialize(new { ok = false, error = $"Unknown tool '{toolName}'" })
        };
    }

    private static int PrintHelp()
    {
        Console.WriteLine(@"CLI Agent (C#)

Usage:
  dotnet run -- chat [--base-url ...] [--api-key ...] [--model ...] [--temperature 0.2]
  dotnet run -- ask  ""your question"" [--base-url ...] [--api-key ...] [--model ...] [--temperature 0.2]

Environment variables:
  OPENWEBUI_URL, OPENWEBUI_API_KEY, OPENWEBUI_MODEL, ALLOW_SHELL_WRITE
");
        return 1;
    }

    private static (string? baseUrl, string? apiKey, string? model, double temperature) ParseOptions(string[] args)
    {
        string? baseUrl = null, apiKey = null, model = null; double temperature = 0.2;
        foreach (var a in args)
        {
            if (!a.StartsWith("--")) continue;
            var parts = a.Split('=', 2);
            var key = parts[0]; var val = parts.Length > 1 ? parts[1] : null;
            switch (key)
            {
                case "--base-url": baseUrl = val; break;
                case "--api-key": apiKey = val; break;
                case "--model": model = val; break;
                case "--temperature": if (double.TryParse(val, out var t)) temperature = t; break;
            }
        }
        return (baseUrl, apiKey, model, temperature);
    }

    private static void TryLoadDotEnv()
    {
        try
        {
            var dir = new DirectoryInfo(Directory.GetCurrentDirectory());
            FileInfo? envFile = null;
            for (var cur = dir; cur is not null; cur = cur.Parent)
            {
                var candidate = Path.Combine(cur.FullName, ".env");
                if (File.Exists(candidate))
                {
                    envFile = new FileInfo(candidate);
                    break;
                }
            }
            if (envFile is null) return;
            foreach (var raw in File.ReadAllLines(envFile.FullName))
            {
                var line = raw.Trim();
                if (string.IsNullOrEmpty(line) || line.StartsWith("#")) continue;
                var idx = line.IndexOf('=');
                if (idx <= 0) continue;
                var key = line[..idx].Trim();
                var val = line[(idx + 1)..].Trim().Trim('"');
                if (!string.IsNullOrEmpty(key))
                {
                    Environment.SetEnvironmentVariable(key, val);
                }
            }
        }
        catch
        {
            // best-effort; ignore parse errors
        }
    }
}
