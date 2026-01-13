# CLI Agent (C# / .NET 8)

A minimal CLI agent written in C# that uses Open WebUI as the LLM provider (OpenAI-compatible API) and supports a safe Shell tool. It mirrors the Python agent’s features.

## Features
- Open WebUI chat completions (OpenAI-compatible)
- Interactive chat loop (`chat`) and one-shot (`ask`)
- Tool calling via simple JSON: { "tool": "shell", "input": "echo hi" }
- Cross-platform shell execution (PowerShell on Windows, Bash on Linux/macOS)
- Safety guardrails (blocks destructive commands unless overridden)

## Requirements
- .NET 8 SDK
- Open WebUI URL and API key

## Quick Start

1) Set env vars (or use flags):

```powershell
$env:OPENWEBUI_URL = "http://localhost:8181"
$env:OPENWEBUI_API_KEY = "<your_api_key>"
$env:OPENWEBUI_MODEL = "gpt-4o-mini"
```

2) Build and run:

```powershell
cd cli_agent_cs
dotnet build

# Interactive chat
dotnet run -- chat

# One-off
dotnet run -- ask "List files in current directory"
```

## Options
- `--base-url` Open WebUI base URL
- `--api-key`  Open WebUI API key
- `--model`    Model name configured in Open WebUI
- `--temperature` Sampling temperature (default 0.2)

## Safety
- Destructive shell commands are blocked by default (e.g., `rm -rf /`, `format`, `diskpart`, etc.).
- To allow potentially destructive commands, set `ALLOW_SHELL_WRITE=true`:

```powershell
$env:ALLOW_SHELL_WRITE = "true"
```

## Notes
- The agent tries `/api/v1/chat/completions`, then falls back to `/api/chat/completions`.
- Add new tools via `Tools` folder and extend dispatch in `Program.cs`.
