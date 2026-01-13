# Docker Compose Deployment Guide

## Quick Start

### 1. Copy environment template
```bash
cp .env.example .env
```

### 2. Edit `.env` with your credentials
```bash
nano .env
```

### 3. Build and run
```bash
docker-compose up -d
```

### 4. View logs
```bash
docker-compose logs -f confluence-crawler
```

## Configuration

All configuration is done via the `.env` file:

- **CONFLUENCE_URL**: Your Confluence instance URL
- **CONFLUENCE_USERNAME**: Your Confluence email
- **CONFLUENCE_API_TOKEN**: Generate from Atlassian account settings
- **CONFLUENCE_SPACES**: Comma-separated space keys
- **OPENWEBUI_URL**: Your Open WebUI instance URL
- **OPENWEBUI_API_KEY**: Get from Open WebUI settings
- **OPENWEBUI_KB_ID**: Optional, leave empty for per-space KBs

## Commands

### Start the crawler
```bash
docker-compose up -d
```

### Stop the crawler
```bash
docker-compose down
```

### View logs
```bash
docker-compose logs -f
```

### Run with custom options
```bash
docker-compose run --rm confluence-crawler --spaces "SPACE1,SPACE2" --concurrency 5
```

### Rebuild after code changes
```bash
docker-compose build
docker-compose up -d
```

### View checkpoint progress
```bash
cat data/openwebui_ingest_progress.json
```

## Scheduling with Cron

To run the crawler on a schedule, add to crontab:

```bash
# Run daily at 2 AM
0 2 * * * cd /path/to/Ai-Toolset && docker-compose run --rm confluence-crawler
```

## Troubleshooting

### Check container status
```bash
docker-compose ps
```

### View detailed logs
```bash
docker-compose logs --tail=100 confluence-crawler
```

### Access container shell
```bash
docker-compose exec confluence-crawler /bin/bash
```

### Clear checkpoint and restart
```bash
rm data/openwebui_ingest_progress.json
docker-compose restart
```

## Data Persistence

Checkpoint files are stored in `./data/` which is mounted as a volume. This ensures:
- Progress is preserved across container restarts
- Multiple runs can resume from last checkpoint
- Data persists even if container is removed

## Network Configuration

If Open WebUI is running in another Docker network:

```yaml
networks:
  crawler-network:
    external: true
    name: openwebui_network
```

Or use host network mode:

```yaml
services:
  confluence-crawler:
    network_mode: host
```
