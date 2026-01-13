# Web UI for Confluence Crawler

A modern, responsive web interface to control and monitor the Confluence to Open WebUI crawler.

## Features

- **Real-time Status Monitoring**: Live updates of crawler status, PID, and runtime
- **Progress Dashboard**: Visual progress bars showing:
  - Overall progress (total pages, completed pages, percentage)
  - Per-space progress breakdown
  - Current space being processed
- **Live Log Streaming**: Real-time log output with auto-scroll and search
- **Configuration Management**: Edit all settings through the UI:
  - Confluence connection settings
  - Open WebUI API credentials
  - Processing options
- **Control Panel**: Start/stop crawler with custom parameters:
  - Specify spaces to crawl
  - Set Knowledge Base ID (optional)
  - Adjust concurrency level
- **Checkpoint Management**: 
  - View current checkpoint status
  - Clear checkpoint to restart
  - Download checkpoint file

## Quick Start

### Option 1: Standalone (Local Development)

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the Web UI:
```bash
python webui.py
```

3. Open your browser to: http://localhost:5000

### Option 2: Docker Compose (Production)

The Web UI is automatically included in the Docker Compose stack.

1. Update `docker-compose.yml` to expose the Web UI port:
```yaml
services:
  confluence-crawler:
    ports:
      - "5000:5000"
```

2. Build and run:
```bash
docker compose up -d
```

3. Access the Web UI at: http://your-server:5000

## Usage

### Initial Configuration

1. Click the **Configuration** button
2. Fill in your credentials:
   - **Confluence URL**: Your Atlassian instance URL
   - **Username**: Your Confluence email
   - **API Token**: Generate at https://id.atlassian.com/manage-profile/security/api-tokens
   - **Open WebUI URL**: Your Open WebUI instance
   - **Open WebUI API Key**: From your Open WebUI settings
3. Click **Save Configuration**

### Running the Crawler

1. Enter the **Confluence Spaces** you want to crawl (comma-separated)
2. Optionally specify a **Knowledge Base ID** (leave empty for per-space KBs)
3. Set **Concurrency Level** (1-10, default: 3)
4. Click **Start Crawler**
5. Monitor progress in real-time through:
   - Status bar
   - Progress dashboard
   - Live logs

### Managing the Crawler

- **Stop**: Click the Stop button to gracefully terminate
- **Clear Checkpoint**: Remove progress data to restart from beginning
- **Download Checkpoint**: Save current progress as JSON file

## Architecture

### Backend (`webui.py`)

- **Flask**: Web server framework
- **Flask-SocketIO**: WebSocket support for real-time updates
- **Subprocess Management**: Controls the crawler process
- **Checkpoint Monitoring**: Watches for progress updates
- **Log Streaming**: Captures and broadcasts stdout/stderr

### Frontend

- **HTML/CSS/JavaScript**: Modern, responsive UI
- **Socket.IO Client**: Real-time bidirectional communication
- **REST API**: Configuration and control endpoints

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/config` | GET | Get current configuration |
| `/api/config` | POST | Save configuration |
| `/api/start` | POST | Start the crawler |
| `/api/stop` | POST | Stop the crawler |
| `/api/status` | GET | Get current status |
| `/api/logs` | GET | Get recent logs |
| `/api/checkpoint/clear` | POST | Clear checkpoint |
| `/api/checkpoint/download` | GET | Download checkpoint file |

### WebSocket Events

| Event | Direction | Description |
|-------|-----------|-------------|
| `connect` | Client → Server | Initial connection |
| `status` | Server → Client | Status updates |
| `log` | Server → Client | Log messages |
| `checkpoint` | Server → Client | Progress updates |

## Security Considerations

1. **Change the Secret Key**: Update `SECRET_KEY` in production:
```bash
export SECRET_KEY="your-random-secret-key"
```

2. **Use HTTPS**: In production, run behind a reverse proxy (nginx/traefik)

3. **Restrict Access**: Add authentication or firewall rules

4. **Protect Credentials**: Never commit `.env` files with real credentials

## Screenshots

### Control Panel
- Start/stop controls
- Parameter inputs
- Configuration button

### Progress Dashboard
- Overall statistics
- Per-space progress bars
- Real-time updates

### Live Logs
- Colored terminal output
- Auto-scroll option
- Search and filter

## Troubleshooting

### Web UI won't start

**Error**: `Address already in use`
```bash
# Check what's using port 5000
netstat -ano | findstr :5000

# Kill the process or change the port
# In webui.py, change: socketio.run(app, host='0.0.0.0', port=5001)
```

### Can't connect to WebSocket

**Error**: Connection refused

1. Check firewall settings
2. Ensure port 5000 is accessible
3. Verify browser doesn't block WebSocket connections

### Crawler won't start from UI

**Error**: Configuration not loaded

1. Verify `.env` file exists
2. Check file permissions
3. Review logs in the browser console (F12)

### Progress not updating

**Issue**: Dashboard shows 0%

1. Ensure checkpoint file path is correct
2. Check crawler is actually running
3. Verify checkpoint interval is reasonable (default: 5 minutes)

## Development

### File Structure

```
.
├── webui.py                 # Flask backend
├── templates/
│   └── index.html          # Main HTML template
├── static/
│   ├── style.css           # Styling
│   └── app.js              # Frontend JavaScript
└── data/
    └── *.json              # Checkpoint files
```

### Extending the UI

Add new features by:

1. **Backend**: Add route in `webui.py`
```python
@app.route('/api/my-feature', methods=['POST'])
def my_feature():
    # Your code here
    return jsonify({'success': True})
```

2. **Frontend**: Add function in `app.js`
```javascript
async function myFeature() {
    const result = await apiCall('/api/my-feature', 'POST', data);
    showToast(result.message, 'success');
}
```

3. **UI**: Add button in `index.html`
```html
<button class="btn btn-primary" onclick="myFeature()">
    <i class="fas fa-star"></i> My Feature
</button>
```

## Future Enhancements

- [ ] User authentication/authorization
- [ ] Multi-user support with role-based access
- [ ] Historical run statistics and charts
- [ ] Email/Slack notifications on completion
- [ ] Scheduled crawls (cron-like)
- [ ] Export logs to file
- [ ] Dark mode toggle
- [ ] Mobile app integration

## License

Same as the parent project.

## Support

For issues or questions about the Web UI, please open an issue on GitHub.
