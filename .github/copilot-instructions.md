# GitHub Copilot Instructions - AI Toolset

## Project Overview

** OMARINO AI Toolset** is a comprehensive solution for integrating Confluence documentation into Open WebUI (an open-source LLM interface) with support for interactive CLI agents.

### Core Mission
Automatically crawl and ingest Confluence content into Open WebUI knowledge bases, enabling intelligent document search and retrieval through LLM-powered queries, with interactive CLI tools for advanced use cases.

---

## Architecture & Components

### 1. **Python Crawler & Web UI** (`crawl4openwebui.py` + `webui.py`)
- **Purpose**: Extract Confluence pages and ingest them into Open WebUI knowledge bases
- **Key Features**:
  - Per-space knowledge bases (one KB per Confluence space, e.g., "Confluence - KUB")
  - Smart table conversion (HTML → Markdown/CSV with row chunking)
  - Metadata extraction (authors, labels, version history, @mentions)
  - Resumable operations with checkpoint system (saves every 5 minutes)
  - Web UI dashboard with real-time progress tracking via WebSocket
  - Multi-format upload fallback (`.md` → `.txt` → fragments)
  - Concurrent processing (configurable parallelism, default 3)
  - Language detection (German/English)
  - Macro conversion (info boxes, code blocks, expand macros)
  - Diagram detection (draw.io, Gliffy with placeholders)

**Technology Stack**: Flask, requests, atlassian-python-api, BeautifulSoup4, pandas, tqdm

**Key Files**:
- `crawl4openwebui.py`: Main crawler logic (930 lines)
- `webui.py`: Flask app with WebSocket streaming (251 lines)
- `templates/index.html`: Dashboard UI
- `static/app.js`, `static/style.css`: Frontend

### 2. **.NET CLI Agent** (`cli_agent_cs/`)
- **Purpose**: Interactive LLM agent with shell tool support for automation
- **Key Features**:
  - OpenAI-compatible chat completions via Open WebUI
  - Interactive chat loop (`chat`) and one-shot queries (`ask`)
  - JSON-based tool calling: `{"tool": "shell", "input": "command"}`
  - Cross-platform shell execution (PowerShell on Windows, Bash on Unix)
  - Safety guardrails (blocks destructive commands unless `ALLOW_SHELL_WRITE=true`)
  - Markdown rendering for formatted output
  - Fallback endpoint detection (`/api/v1/chat/completions` → `/api/chat/completions`)

**Technology Stack**: .NET 8, C#, HttpClient

**Key Files**:
- `Program.cs`: Main agent loop with tool dispatch (219 lines)
- `OpenWebUIClient.cs`: HTTP client for Open WebUI API
- `ShellTool.cs`: Safe shell command execution
- `MarkdownRenderer.cs`: Terminal-friendly markdown rendering

### 3. **Infrastructure**
- **Docker**: Multi-stage Dockerfile for Python crawler
- **Docker Compose**: Orchestrates crawler + data persistence
- **GitHub Actions**: CI/CD workflows for testing, building, releasing

---

## Configuration & Environment Variables

### Confluence Connection
```
CONFLUENCE_URL=https://your-domain.atlassian.net/wiki
CONFLUENCE_USERNAME=email@domain.com
CONFLUENCE_API_TOKEN=<api-token>
CONFLUENCE_SPACES=KUB,TEN,CUR  # Comma-separated space keys
```

### Open WebUI Connection
```
OPENWEBUI_URL=http://localhost:8181
OPENWEBUI_API_KEY=<required-api-key>
OPENWEBUI_KB_ID=<optional-kb-id>  # If empty, creates separate KB per space
```

### Processing Options
```
MAX_TABLE_ROWS_PER_CHUNK=50
UPLOAD_TABLES_AS_CSV=true
FALLBACK_FRAGMENT_CHARS=50000
CHECKPOINT_PATH=openwebui_ingest_progress.json
CHECKPOINT_INTERVAL_SEC=300
```

### CLI Agent
```
OPENWEBUI_URL=http://localhost:8181
OPENWEBUI_API_KEY=<api-key>
OPENWEBUI_MODEL=gpt-4o-mini
ALLOW_SHELL_WRITE=false  # Set true to allow destructive commands
```

---

## Data Flow

```
Confluence Pages
        ↓
   [HTML Fetch]
        ↓
[Content Processing]
   - HTML → Markdown
   - Table chunking
   - Metadata extraction
        ↓
   [Upload to Open WebUI]
   - MD/TXT/Fragment fallback
   - Per-space KB mapping
        ↓
[Knowledge Base]
   (Searchable/Queryable)
        ↓
[CLI Agent / Web UI]
   (User Interaction)
```

---

## Development Guidelines

### Code Style & Practices
- **Python**: PEP 8, type hints where helpful
- **C#**: Microsoft naming conventions, async/await patterns
- **Error Handling**: Graceful degradation (optional dependencies marked with `_HAVE_X` flags)
- **Logging**: Use standard logging module (Python) or Console (C#)
- **Testing**: Unit tests for core functions (table conversion, HTML parsing)

### Adding New Features
1. **Python Components**: Add functions with clear docstrings, maintain checkpoint compatibility
2. **.NET Components**: Follow async patterns, add tool dispatch entries in `Program.cs`
3. **Tools**: Create in `cli_agent_cs/Tools/` directory, implement `ITool` interface (if added)
4. **Configuration**: Use environment variables, document in `README.md`

### Testing
- **Python**: Run syntax check with `python -m py_compile`
- **.NET**: `dotnet build`, `dotnet run -- ask "test"`
- **Docker**: `docker compose up` for integration testing

---

## Suggested New Features for CLI Agent

### High Priority
1. **File Operations Tool**
   - Read files: `{"tool": "file_read", "input": "/path/to/file.txt"}`
   - Write files: `{"tool": "file_write", "input": {"path": "...", "content": "..."}}`
   - List directories: `{"tool": "file_list", "input": "/path"}`
   - **Rationale**: Common task for DevOps/automation workflows

2. **HTTP Request Tool**
   - Make GET/POST/PUT/DELETE requests
   - Parse JSON responses
   - **Rationale**: API testing, external service integration

3. **Open WebUI Knowledge Base Tool**
   - Query knowledge bases: `{"tool": "kb_search", "input": "search query"}`
   - Upload documents: `{"tool": "kb_upload", "input": {"kb_id": "...", "content": "..."}}`
   - List KBs: `{"tool": "kb_list", "input": ""}`
   - **Rationale**: Tighter integration with Open WebUI knowledge system

### Medium Priority
4. **Environment Variable Tool**
   - Get/set env vars safely
   - List all env vars
   - **Rationale**: Configuration management without shell exposure

5. **Python Script Execution Tool**
   - Execute Python code snippets with sandboxing
   - `{"tool": "python_exec", "input": "import json; print(json.dumps({'result': 42}))"}`
   - **Rationale**: Data transformation, quick calculations

6. **Git Tool**
   - Commit, push, pull, status
   - `{"tool": "git", "input": "commit -m 'automated: update docs'"}`
   - **Rationale**: CI/CD automation

7. **Docker Tool**
   - Build, run, stop containers
   - List images/containers
   - **Rationale**: Container orchestration

### Lower Priority
8. **Database Tool**
   - SQL query execution (PostgreSQL, MySQL)
   - Schema introspection
   - **Rationale**: Data pipeline automation

9. **Email Tool**
   - Send emails with attachments
   - **Rationale**: Notifications, reporting

10. **Scheduled Tasks Tool**
    - Schedule commands to run at specific times
    - List scheduled tasks
    - **Rationale**: Cron-like automation

11. **Confluence Tool** (Python + C#)
    - Query Confluence pages directly from CLI agent
    - Create/update pages
    - **Rationale**: Direct Confluence integration without crawler

12. **Conversation History Export**
    - Save chat history to markdown/JSON
    - Search conversation history
    - **Rationale**: Auditability, knowledge retention

---

## Implementation Priorities

### Phase 1 (Next Sprint)
- ✅ File Operations Tool
- ✅ HTTP Request Tool
- ✅ Open WebUI KB Tool

### Phase 2
- Python Script Execution
- Git Tool
- Conversation History Export

### Phase 3
- Docker Tool
- Database Tool
- Environment Variable Tool

---

## Code Patterns & Examples

### Adding a New Tool (C# CLI Agent)

```csharp
// 1. Create Tools/MyTool.cs
namespace CliAgentCs.Tools;

public static class MyTool
{
    public static string Run(string input)
    {
        // Process input
        return JsonSerializer.Serialize(new { ok = true, result = "..." });
    }
}

// 2. Update Program.cs
private static string RunTool(string toolName, string input)
{
    return toolName switch
    {
        "shell" => JsonSerializer.Serialize(ShellTool.Run(input)),
        "mytool" => MyTool.Run(input),  // Add here
        _ => JsonSerializer.Serialize(new { ok = false, error = $"Unknown tool '{toolName}'" })
    };
}

// 3. Update System Prompt to document the new tool
const string SystemPrompt = "...Available tools: shell, mytool...";
```

### Adding a Python Handler (Crawler)

```python
def process_confluence_macro(html_element):
    """Convert Confluence macro to Markdown equivalent."""
    macro_type = html_element.get('class', '')
    # ... conversion logic
    return markdown_output

# Register in the main conversion pipeline
def convert_html_to_markdown(html):
    # ... existing code
    for macro in soup.find_all(class_=re.compile('confluence-macro')):
        markdown = process_confluence_macro(macro)
        macro.replace_with(markdown)
```

---

## Testing Checklist for New Features

- [ ] Environment variables work correctly
- [ ] Error handling graceful (no crashes)
- [ ] Logging clear and informative
- [ ] Works offline/gracefully degrades
- [ ] Documentation updated
- [ ] GitHub Actions CI passes
- [ ] Docker image builds successfully

---

## Useful Commands

### Python Crawler
```bash
python crawl4openwebui.py --spaces "KUB,TEN"
python crawl4openwebui.py --help
```

### Web UI
```bash
python webui.py
# Open http://localhost:5000
```

### CLI Agent
```bash
dotnet run -- chat
dotnet run -- ask "List current directory"
```

### Docker
```bash
docker compose up --build
docker compose logs -f
```

### Git/Release
```bash
git tag v1.0.1
git push origin v1.0.1  # Triggers GitHub Actions release
```

---

## Links & Resources

- **Open WebUI**: https://github.com/open-webui/open-webui
- **Confluence API**: https://developer.atlassian.com/cloud/confluence/rest/v2/
- **.NET Async**: https://docs.microsoft.com/en-us/dotnet/csharp/asynchronous-programming/
- **GitHub Actions**: https://docs.github.com/en/actions

---

## Key Metrics & Monitoring

- **Crawler Performance**: Pages/minute, table chunks created, upload success rate
- **Web UI**: Real-time checkpoint updates, log streaming latency
- **CLI Agent**: Response time, tool execution success rate, safety blocks triggered

---

## Known Limitations & Tech Debt

1. **Confluence Macros**: Not all macros are perfectly converted (fallback to code blocks)
2. **Large Tables**: May be chunked; users should verify data integrity
3. **Concurrent Uploads**: Limited to 3 by default; higher values may timeout
4. **CLI Agent Safety**: Destructive commands require env var override (not sophisticated)
5. **No Authentication**: CLI agent doesn't support basic auth for shell commands

**Recommendations for Future**:
- Implement pluggable safety policy system for shell tool
- Add macro conversion registry/plugin system
- Implement rate limiting for Open WebUI API
- Add multi-user session management for Web UI

---

## Questions? Feedback?

For architectural decisions or feature discussions, refer to:
- `README.md` - User-facing documentation
- `WEBUI.md` - Web UI specifics
- `DOCKER.md` - Container deployment
- GitHub Issues & Discussions
