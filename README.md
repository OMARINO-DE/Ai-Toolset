# AI Toolset for Open WebUI

A comprehensive solution for Confluence documentation ingestion and intelligent automation. Combines a robust Python crawler with advanced table handling and a powerful .NET CLI agent for LLM-powered task automation.

## Components

1. **Confluence Crawler** - Python tool for crawling Confluence spaces and ingesting content into Open WebUI knowledge bases
2. **CLI Agent** - .NET interactive assistant with tool support for automation and shell operations
3. **Web UI** - Real-time dashboard for monitoring and controlling the crawler

## Features

### � Confluence Crawler
- **Modern Web UI**: Control panel with real-time status, progress tracking, and live logs
- **Multi-space crawling**: Fetch pages from multiple Confluence spaces simultaneously
- **Per-space knowledge bases (with reuse)**: Automatically creates or reuses a separate Open WebUI knowledge base for each Confluence space, named `Confluence - <Space Name>`. Existing KBs are detected and reused (no duplicates).
- **Enhanced metadata extraction**: Captures authors, labels, version history, and @mentions
- **Smart table conversion**: Preserves tables with Markdown formatting and optional CSV export
- **Confluence macro conversion**: Transforms info boxes, code blocks, expand macros, and more to Markdown
- **Diagram detection**: Identifies draw.io and Gliffy diagrams with placeholders
- **LaTeX support**: Preserves mathematical equations in proper format
- **Progress tracking**: Visual progress bar with ETA using tqdm + real-time per-space progress dashboard in the Web UI (live updates after each page).
- **Resumable ingestion**: Automatic checkpoint system allows resuming interrupted operations
- **Robust upload strategy**: Multi-layer fallback system handles various upload scenarios
- **Language detection**: Automatically detects content language (German/English)

### 📊 Table Processing
- Converts HTML tables to clean Markdown format
- Chunks large tables (configurable row limit, default: 50 rows)
- Optional CSV file generation for data tables
- Uses pandas, tabulate, and BeautifulSoup for high-quality conversion
- Graceful degradation when dependencies are missing

### 🔄 Reliability Features
- **Checkpoint & resume**: Auto-saves progress every 5 minutes
- **Multi-format upload**: Tries `.md` → `.txt` → fragments if needed
- **Concurrent processing**: Configurable parallel uploads (default: 3)
- **Error tracking**: Detailed logging of failed/skipped pages
- **Atomic operations**: Safe checkpoint file writes

### 🤖 CLI Agent (.NET)
- **Interactive LLM Agent**: Chat with Open WebUI models through a clean terminal interface
- **Tool Support**: Execute shell commands safely through LLM-directed tool calls
- **Cross-Platform**: Works on Windows (PowerShell), macOS, and Linux (Bash)
- **Safety Guardrails**: Blocks destructive commands by default (configurable)
- **One-Shot & Chat Modes**: Quick queries or persistent conversations
- **Markdown Rendering**: Formatted terminal output for readability
- **OpenAI-Compatible**: Uses Open WebUI's chat completions API

**Use Cases:**
- Automated DevOps tasks guided by natural language
- Interactive system administration with AI assistance
- CI/CD pipeline automation with LLM decision-making
- Quick one-off queries without leaving the terminal

## Prerequisites

### Confluence Crawler
- Python 3.7+
- Open WebUI instance with API access
- Confluence instance with API credentials

### CLI Agent
- .NET 8 SDK
- Open WebUI instance with API access
- Configured LLM model in Open WebUI

### Python Dependencies

**Required:**
```bash
pip install requests atlassian-python-api
```

**Optional (recommended for full features):**
```bash
pip install beautifulsoup4 lxml pandas tabulate langdetect tqdm
```

### .NET Dependencies
```bash
# Install .NET 8 SDK from https://dotnet.microsoft.com/download
dotnet --version  # Verify installation
```

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd Ai-Toolset
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Set up environment variables (see Configuration below)

## Quick Start with Web UI 🎨

The easiest way to use this tool is through the Web UI or Docker Compose:

```bash
# Option 1: Local (Python)
pip install -r requirements.txt
python webui.py

# Option 2: Docker Compose (recommended)
docker compose up --build -d
```\n

Then open your browser to **http://localhost:5000**

The Web UI provides:
- ✅ Real-time status and progress tracking
- ✅ Live log streaming
- ✅ Easy configuration management
- ✅ Start/stop controls
- ✅ Checkpoint management

The dashboard shows each space's total pages, completed pages, remaining count and updates immediately after every page ingestion (thanks to incremental checkpoint writes).

Knowledge bases appear in Open WebUI as `Confluence - <Space Name>` and are reused across runs; delete in Open WebUI only if you want a fresh re-index.

**For detailed Web UI documentation, see [WEBUI.md](WEBUI.md)**

---

## Quick Start with CLI Agent 🤖

The CLI Agent provides an interactive LLM-powered terminal assistant:

### Setup

1. Set environment variables:
```bash
# Linux/macOS
export OPENWEBUI_URL="http://localhost:8181"
export OPENWEBUI_API_KEY="your_api_key"
export OPENWEBUI_MODEL="gpt-4o-mini"

# Windows PowerShell
$env:OPENWEBUI_URL = "http://localhost:8181"
$env:OPENWEBUI_API_KEY = "your_api_key"
$env:OPENWEBUI_MODEL = "gpt-4o-mini"
```

2. Build and run:
```bash
cd cli_agent_cs
dotnet build

# Interactive chat mode
dotnet run -- chat

# One-shot query mode
dotnet run -- ask "What files are in the current directory?"
```

### Usage Examples

**Interactive Chat:**
```bash
$ dotnet run -- chat

You> List all .py files in the current directory
Agent> I'll check the directory for Python files.
[Tool Call: shell] ls *.py

crawl4openwebui.py
webui.py

You> Count the lines in each file
Agent> [Tool Call: shell] wc -l *.py

  930 crawl4openwebui.py
  251 webui.py
 1181 total

You> exit
```

**One-Shot Queries:**
```bash
# Quick file operations
dotnet run -- ask "Show disk usage"

# Check system info
dotnet run -- ask "What's my Python version?"

# Git operations
dotnet run -- ask "Show git status"
```

### Command-Line Options
```bash
dotnet run -- [command] [options]

Commands:
  chat              Interactive chat mode
  ask "question"    One-shot query mode

Options:
  --base-url <url>        Open WebUI URL (default: env OPENWEBUI_URL)
  --api-key <key>         API key (default: env OPENWEBUI_API_KEY)
  --model <model>         Model name (default: env OPENWEBUI_MODEL or gpt-4o-mini)
  --temperature <temp>    Sampling temperature (default: 0.2)
```

### Safety Configuration

By default, the CLI agent blocks potentially destructive commands like `rm -rf`, `format`, `del`, etc.

To enable destructive operations (use with caution):
```bash
# Linux/macOS
export ALLOW_SHELL_WRITE=true

# Windows PowerShell
$env:ALLOW_SHELL_WRITE = "true"
```

**Blocked commands (default):**
- `rm -rf`, `rm -fr`, `rmdir /s`
- `del /s`, `del /f`, `del /q`
- `format`, `mkfs`, `dd if=`
- `diskpart`, `fdisk`
- Pipe redirects to system files (`> /dev/`, `> /etc/`)

### Tool Calling

The agent communicates with tools using JSON:
```json
{"tool": "shell", "input": "ls -la"}
```

The LLM automatically generates these calls when needed - you just ask in natural language!

**For detailed CLI agent documentation, see [cli_agent_cs/README.md](cli_agent_cs/README.md)**

---

## Command-Line Usage (Crawler)

For automation or headless operation, you can use the crawler CLI directly:

## Configuration

Configure the tool using environment variables:

### Confluence Settings
```bash
CONFLUENCE_URL="https://your-domain.atlassian.net/wiki"
CONFLUENCE_USERNAME="your-email@domain.com"
CONFLUENCE_API_TOKEN="your-api-token"
CONFLUENCE_SPACES="SPACE1,SPACE2,SPACE3"  # Comma-separated space keys
```

### Open WebUI Settings
```bash
OPENWEBUI_URL="http://localhost:8181"
OPENWEBUI_API_KEY="your-api-key"          # Required for both crawler and CLI agent
OPENWEBUI_MODEL="gpt-4o-mini"             # For CLI agent only
OPENWEBUI_KB_ID="kb_id"                   # Optional: if set, uses single KB for all spaces (legacy mode)
                                          # If empty, creates separate KB per space (recommended)
```

### CLI Agent Settings
```bash
OPENWEBUI_URL="http://localhost:8181"
OPENWEBUI_API_KEY="your-api-key"
OPENWEBUI_MODEL="gpt-4o-mini"             # Model configured in Open WebUI
ALLOW_SHELL_WRITE="false"                 # Set to "true" to allow destructive commands
```

### Processing Options
```bash
MAX_TABLE_ROWS_PER_CHUNK="50"             # Rows per table chunk
UPLOAD_TABLES_AS_CSV="true"               # Export tables as CSV files
FALLBACK_FRAGMENT_CHARS="50000"           # Fragment size for large content
```

### Checkpoint Settings
```bash
CHECKPOINT_PATH="openwebui_ingest_progress.json"
CHECKPOINT_INTERVAL_SEC="300"             # Save progress every 5 minutes
```

### Using .env File (Recommended)
Create a `.env` file in the project root:
```bash
cp .env.example .env
# Edit .env with your credentials
```

Then load it before running:
```bash
# PowerShell
Get-Content .env | ForEach-Object { if ($_ -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2]) } }

# Bash/Linux
export $(cat .env | xargs)
```

## Usage

### Basic Usage (Recommended - Creates Separate KB per Space)
```bash
# Creates "Confluence - SPACE1", "Confluence - SPACE2", etc.
python crawl4openwebui.py --spaces "SPACE1,SPACE2,SPACE3"
```

### Legacy Mode (Single KB for All Spaces)
```bash
# Use existing knowledge base for all spaces
python crawl4openwebui.py --spaces "SPACE1,SPACE2" --kb-id "kb_123abc"

# Or set OPENWEBUI_KB_ID environment variable
export OPENWEBUI_KB_ID="kb_123abc"
python crawl4openwebui.py
```

### Additional Options
```bash
# Adjust concurrency for faster processing
python crawl4openwebui.py --spaces "DEV,PROD,QA" --concurrency 5

# Use default spaces from CONFLUENCE_SPACES env variable
python crawl4openwebui.py
```

### Command-Line Options
- `--spaces`: Comma-separated Confluence space keys (overrides `CONFLUENCE_SPACES`)
- `--kb-id`: Open WebUI Knowledge ID - if provided, uses single KB for all spaces (legacy mode)
- `--concurrency`: Number of parallel uploads (default: 3)

## How It Works

### 1. Discovery Phase
- Connects to Confluence using API credentials
- Lists all pages in specified spaces
- **Creates separate knowledge base for each space** (e.g., "Confluence - KUB", "Confluence - TEN")
- Loads checkpoint file to skip already-processed pages
- Maps each page to its corresponding knowledge base

### 2. Content Processing
- Fetches page HTML with comprehensive metadata:
  - Title, breadcrumbs, ancestors
  - Author and last modified by
  - Confluence labels/tags
  - Version number and history
  - @mentions of users
- Converts HTML to Markdown preserving structure
- **Confluence macro conversion**:
  - Info/Note/Warning/Tip boxes → Blockquotes with icons
  - Code blocks → Markdown code fences with language
  - Expand macros → HTML `<details>` elements
  - Draw.io/Gliffy diagrams → Placeholder with name
  - LaTeX math → `$$` delimited equations
  - Embedded videos/iframes → Links with descriptions
- Extracts and converts tables to Markdown format
- Optionally exports tables as CSV files
- Detects content language
- Generates rich YAML frontmatter with all metadata

### 3. Upload Strategy
The tool uses a robust multi-layer upload approach, routing each page to its space-specific knowledge base:

1. **Primary**: Upload as `.md` file with `text/markdown` content type
2. **Fallback 1**: Retry as `.txt` with `text/plain` content type
3. **Fallback 2**: Fragment content into ~50KB chunks if file is too large
4. **CSV handling**: Similar multi-format strategy for table exports
5. **Smart routing**: Each page automatically uploaded to its corresponding space's KB

### 4. Checkpoint & Resume
- Initial checkpoint written immediately after discovery for accurate totals
- Incremental checkpoint written after EVERY page (live UI updates)
- Periodic safety writes every `CHECKPOINT_INTERVAL_SEC` (default 300)
- Tracks completed, failed, skipped pages + per-space stats
- Resume by simply running the script again (skips already completed page IDs)
- Checkpoint file: `openwebui_ingest_progress.json`

## Output Structure

Each uploaded page includes rich YAML frontmatter:

```yaml
---
kb: SPACE_NAME
customer: SPACE_NAME
group: group_name
category: category_name
path: SPACE > Parent > Page
tags: tag1, tag2, table, label1, label2
tables:
  - Table 1 Name
  - Table 2 Name
confluence_labels:
  - label1
  - label2
author: John Doe
last_modified_by: Jane Smith
version: 15
mentions: user1, user2, user3
confluence_page_id: 123456
source_url: https://confluence.domain.com/pages/viewpage.action?pageId=123456
version_history_url: https://confluence.domain.com/pages/viewpreviousversions.action?pageId=123456
updated_at: 2025-11-17T10:30:00Z
lang: en
---

# Page Content...

> ℹ️ **INFO**
> This is an info box from Confluence

```python
# Code block with syntax highlighting
print("Hello, World!")
```

<details>
<summary>Click to expand</summary>

Hidden content from expand macro

</details>

📊 **Diagram**: Architecture Overview *(Original diagram from Confluence)*

$$E = mc^2$$

🎥 **Embedded Content**: [https://youtube.com/watch?v=...](https://youtube.com/watch?v=...)
```

## Monitoring & Troubleshooting

### Progress Bar
When `tqdm` is installed, a visual progress bar displays:
- Current/total pages processed
- Elapsed time and ETA
- Processing rate (pages/sec)

```
Ingesting pages: |████████░░░░░░░░| 45/100 [01:23<01:45, 1.2 page/s]
```

### Logging
The tool outputs detailed logs:
- `INFO`: Progress updates, successful uploads
- `WARNING`: Retry attempts, fallback strategies
- `ERROR`: Failed operations with details

### Checkpoint File
Monitor progress via `openwebui_ingest_progress.json` (new structure includes per-space progress):
```json
{
  "version": 1,
  "space_kb_map": {
    "SPACE1": "kb_abc123",
    "SPACE2": "kb_def456"
  },
  "spaces": {
    "SPACE1": {
      "total_pages": 42,
      "done_pages": ["12345", "67890"],
      "done_count": 2,
      "remaining": 40
    },
    "SPACE2": {
      "total_pages": 18,
      "done_pages": [],
      "done_count": 0,
      "remaining": 18
    }
  },
  "started_at": "2025-11-17T10:30:00Z",
  "last_update": "2025-11-17T10:31:12Z",
  "discovered_total": 60,
  "completed": ["12345", "67890"],
  "failed_count": 0,
  "skipped_count": 1,
  "stats": {
    "done": 2,
    "skipped": 1,
    "failed": 0,
    "remaining_estimate": 57
  }
}
```

### Common Issues

**Authentication Failed**
- Verify `CONFLUENCE_USERNAME` and `CONFLUENCE_API_TOKEN`
- Ensure API token has read permissions

**Upload Errors (400)**
- Tool automatically retries with different formats
- Empty CSV (no data rows) now skipped to avoid `400: The content provided is empty`
- Check Open WebUI API key permissions
- Verify API key has permission to create knowledge bases
- Each space has its own KB named `Confluence - <Space Name>` (reused if already present)

**Memory Issues**
- Reduce `--concurrency` value
- Decrease `MAX_TABLE_ROWS_PER_CHUNK`
- Increase `FALLBACK_FRAGMENT_CHARS` for smaller fragments

**Missing Tables or Macros**
- Install optional dependencies: `pip install beautifulsoup4 lxml pandas tabulate tqdm`
- Tables and macros fall back to simple text without these libraries
- Progress bar disabled if `tqdm` not installed

**Missing Metadata**
- Older Confluence versions may not support all metadata fields
- Script gracefully degrades to available fields
- Check Confluence API permissions for label/history access

## Performance Tuning

### Concurrency
- Default: 3 parallel uploads
- Increase for faster processing (network-dependent)
- Decrease if experiencing rate limits or errors

### Table Chunking
- Large tables split into chunks of 50 rows (default)
- Adjust `MAX_TABLE_ROWS_PER_CHUNK` based on table complexity
- Smaller chunks = more uploads but better handling

### Checkpoint Frequency
- Default: Save every 5 minutes (300 seconds)
- Increase `CHECKPOINT_INTERVAL_SEC` to reduce I/O overhead
- Decrease for more frequent progress saves

## Security Considerations

- **Never commit credentials**: Use `.env` file (add to `.gitignore`)
- **API tokens**: Store securely, rotate regularly
- **Permissions**: Use read-only Confluence credentials
- **Network**: Consider running behind VPN for internal Confluence instances

## Development

### Project Structure
```
Ai-Toolset/
├── crawl4openwebui.py          # Confluence crawler
├── webui.py                    # Web UI dashboard (Flask)
├── cli_agent_cs/               # .NET CLI Agent
│   ├── cli_agent_cs.csproj     # Project file
│   ├── Program.cs              # Main agent loop (204 lines)
│   ├── OpenWebUIClient.cs      # HTTP client for Open WebUI API
│   ├── Tools/
│   │   └── ShellTool.cs        # Safe shell command execution
│   └── README.md               # CLI agent documentation
├── static/                     # Web UI assets
│   ├── app.js                  # Frontend JavaScript
│   └── style.css               # Styling
├── templates/
│   └── index.html              # Web UI template
├── README.md                   # This file
├── WEBUI.md                    # Web UI guide
├── DOCKER.md                   # Docker deployment guide
├── Dockerfile                  # Multi-stage build
├── docker-compose.yml          # Container orchestration
├── requirements.txt            # Python dependencies
├── .env.example                # Configuration template
├── .gitignore                  # Git ignore rules
└── openwebui_ingest_progress.json  # Auto-generated checkpoint
```

### Contributing
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## License

[Specify license here]

## Advanced Topics

### CLI Agent Architecture

The CLI agent uses a simple but powerful architecture:

1. **OpenWebUIClient**: HTTP client that communicates with Open WebUI's chat completions API (OpenAI-compatible)
2. **Tool Dispatcher**: Parses LLM responses for tool calls in JSON format: `{"tool": "shell", "input": "command"}`
3. **ShellTool**: Executes shell commands with safety checks and cross-platform support
4. **Chat Loop**: Maintains conversation history and displays formatted responses

**Tool Calling Flow:**
```
User Query → LLM (via Open WebUI) → Tool Call JSON → Tool Execution → Result → LLM → User
```

### Extending the CLI Agent

To add new tools, create a new class in `cli_agent_cs/Tools/`:

```csharp
public static class MyTool
{
    public static object Run(string input)
    {
        // Your tool logic here
        return new { ok = true, result = "..." };
    }
}
```

Then register it in `Program.cs`:
```csharp
private static string RunTool(string toolName, string input)
{
    return toolName switch
    {
        "shell" => JsonSerializer.Serialize(ShellTool.Run(input)),
        "mytool" => JsonSerializer.Serialize(MyTool.Run(input)),
        _ => JsonSerializer.Serialize(new { ok = false, error = $"Unknown tool '{toolName}'" })
    };
}
```

### Future Enhancements

Planned features for the CLI agent:
- File operations tool (read/write/list)
- HTTP request tool (API testing)
- Knowledge base tool (query Open WebUI KBs)
- Git operations tool
- Docker management tool

## Support

For issues, questions, or contributions:
- Open an issue on GitHub
- Check [cli_agent_cs/README.md](cli_agent_cs/README.md) for CLI agent specifics
- See [WEBUI.md](WEBUI.md) for web interface documentation
- Review [DOCKER.md](DOCKER.md) for containerization details

---

**Last Updated**: January 13, 2026
