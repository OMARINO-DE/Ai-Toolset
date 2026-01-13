// WebSocket connection
const socket = io();

// State
let isRunning = false;
let autoScroll = true;

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    loadStatus();
    loadConfig();
    setupSocketListeners();
    
    document.getElementById('autoScroll').addEventListener('change', (e) => {
        autoScroll = e.target.checked;
    });
});

// Socket listeners
function setupSocketListeners() {
    socket.on('connect', () => {
        console.log('WebSocket connected');
    });
    
    socket.on('disconnect', () => {
        console.log('WebSocket disconnected');
    });
    
    socket.on('status', (data) => {
        updateStatus(data);
    });
    
    socket.on('log', (data) => {
        appendLog(data.message);
    });
    
    socket.on('checkpoint', (data) => {
        updateProgress(data);
    });
}

// API calls
async function apiCall(endpoint, method = 'GET', data = null) {
    try {
        const options = {
            method,
            headers: {
                'Content-Type': 'application/json'
            }
        };
        
        if (data) {
            options.body = JSON.stringify(data);
        }
        
        const response = await fetch(endpoint, options);
        const result = await response.json();
        
        if (!response.ok) {
            throw new Error(result.error || 'Request failed');
        }
        
        return result;
    } catch (error) {
        console.error('API call failed:', error);
        showToast(error.message, 'error');
        throw error;
    }
}

// Load status
async function loadStatus() {
    try {
        const data = await apiCall('/api/status');
        updateStatus(data);
        updateProgress(data.checkpoint);
    } catch (error) {
        console.error('Failed to load status:', error);
    }
}

// Update status display
function updateStatus(data) {
    isRunning = data.running;
    
    const statusBar = document.getElementById('statusBar');
    const statusText = document.getElementById('statusText');
    const pidInfo = document.getElementById('pidInfo');
    const timeInfo = document.getElementById('timeInfo');
    const startBtn = document.getElementById('startBtn');
    const stopBtn = document.getElementById('stopBtn');
    
    if (isRunning) {
        statusBar.className = 'status-bar running';
        statusText.textContent = 'Running';
        pidInfo.textContent = `PID: ${data.pid}`;
        
        if (data.started_at) {
            const startTime = new Date(data.started_at);
            timeInfo.textContent = `Started: ${startTime.toLocaleString()}`;
        }
        
        startBtn.disabled = true;
        stopBtn.disabled = false;
    } else {
        statusBar.className = 'status-bar stopped';
        statusText.textContent = 'Stopped';
        pidInfo.textContent = '';
        timeInfo.textContent = '';
        
        startBtn.disabled = false;
        stopBtn.disabled = true;
    }
}

// Update progress display
function updateProgress(checkpoint) {
    if (!checkpoint || Object.keys(checkpoint).length === 0) {
        document.getElementById('totalPages').textContent = '0';
        document.getElementById('completedPages').textContent = '0';
        document.getElementById('progressPercent').textContent = '0%';
        document.getElementById('currentSpace').textContent = '-';
        document.getElementById('progressBar').style.width = '0%';
        document.getElementById('spaceProgress').innerHTML = '';
        return;
    }
    
    const spaces = checkpoint.spaces || {};
    let totalPages = 0;
    let completedPages = 0;
    let currentSpace = '-';
    
    // Calculate totals
    Object.entries(spaces).forEach(([spaceName, spaceData]) => {
        const total = spaceData.total_pages || 0;
        const done = spaceData.done_pages ? spaceData.done_pages.length : 0;
        totalPages += total;
        completedPages += done;
        
        if (done < total) {
            currentSpace = spaceName;
        }
    });
    
    const progress = totalPages > 0 ? Math.round((completedPages / totalPages) * 100) : 0;
    
    // Update overall stats
    document.getElementById('totalPages').textContent = totalPages;
    document.getElementById('completedPages').textContent = completedPages;
    document.getElementById('progressPercent').textContent = `${progress}%`;
    document.getElementById('currentSpace').textContent = currentSpace;
    document.getElementById('progressBar').style.width = `${progress}%`;
    
    // Update space-by-space progress
    const spaceProgressContainer = document.getElementById('spaceProgress');
    spaceProgressContainer.innerHTML = '';
    
    Object.entries(spaces).forEach(([spaceName, spaceData]) => {
        const total = spaceData.total_pages || 0;
        const done = spaceData.done_pages ? spaceData.done_pages.length : 0;
        const spaceProgress = total > 0 ? Math.round((done / total) * 100) : 0;
        
        const spaceItem = document.createElement('div');
        spaceItem.className = 'space-item';
        spaceItem.innerHTML = `
            <div class="space-header">
                <span class="space-name">${spaceName}</span>
                <span class="space-stats">${done} / ${total} pages (${spaceProgress}%)</span>
            </div>
            <div class="space-bar-container">
                <div class="space-bar-fill" style="width: ${spaceProgress}%"></div>
            </div>
        `;
        spaceProgressContainer.appendChild(spaceItem);
    });
}

// Start crawler
async function startCrawler() {
    const spaces = document.getElementById('spaces').value.trim();
    const kb_id = document.getElementById('kb_id').value.trim();
    const concurrency = parseInt(document.getElementById('concurrency').value);
    
    if (!spaces) {
        showToast('Please enter at least one Confluence space', 'warning');
        return;
    }
    
    try {
        const result = await apiCall('/api/start', 'POST', {
            spaces,
            kb_id,
            concurrency
        });
        
        showToast(result.message, 'success');
        loadStatus();
    } catch (error) {
        console.error('Failed to start crawler:', error);
    }
}

// Stop crawler
async function stopCrawler() {
    if (!confirm('Are you sure you want to stop the crawler?')) {
        return;
    }
    
    try {
        const result = await apiCall('/api/stop', 'POST');
        showToast(result.message, 'success');
        loadStatus();
    } catch (error) {
        console.error('Failed to stop crawler:', error);
    }
}

// Append log
function appendLog(message) {
    const logContainer = document.getElementById('logContainer');
    const logEntry = document.createElement('div');
    logEntry.className = 'log-entry';
    logEntry.textContent = message;
    logContainer.appendChild(logEntry);
    
    // Keep only last 500 lines
    while (logContainer.children.length > 500) {
        logContainer.removeChild(logContainer.firstChild);
    }
    
    // Auto-scroll
    if (autoScroll) {
        logContainer.scrollTop = logContainer.scrollHeight;
    }
}

// Clear logs
function clearLogs() {
    document.getElementById('logContainer').innerHTML = '';
}

// Clear checkpoint
async function clearCheckpoint() {
    if (!confirm('Are you sure you want to clear the checkpoint? This will restart the crawl from the beginning.')) {
        return;
    }
    
    try {
        const result = await apiCall('/api/checkpoint/clear', 'POST');
        showToast(result.message, 'success');
        updateProgress({});
    } catch (error) {
        console.error('Failed to clear checkpoint:', error);
    }
}

// Download checkpoint
function downloadCheckpoint() {
    window.location.href = '/api/checkpoint/download';
}

// Configuration modal
async function showConfigModal() {
    try {
        const config = await apiCall('/api/config');
        
        // Populate form
        document.getElementById('config_confluence_url').value = config.CONFLUENCE_URL || '';
        document.getElementById('config_confluence_username').value = config.CONFLUENCE_USERNAME || '';
        document.getElementById('config_confluence_token').value = config.CONFLUENCE_API_TOKEN || '';
        document.getElementById('config_confluence_spaces').value = config.CONFLUENCE_SPACES || '';
        
        document.getElementById('config_openwebui_url').value = config.OPENWEBUI_URL || '';
        document.getElementById('config_openwebui_key').value = config.OPENWEBUI_API_KEY || '';
        document.getElementById('config_openwebui_kb_id').value = config.OPENWEBUI_KB_ID || '';
        
        document.getElementById('config_max_table_rows').value = config.MAX_TABLE_ROWS_PER_CHUNK || '50';
        document.getElementById('config_upload_csv').value = config.UPLOAD_TABLES_AS_CSV || 'true';
        document.getElementById('config_fallback_chars').value = config.FALLBACK_FRAGMENT_CHARS || '50000';
        
        // Show modal
        document.getElementById('configModal').style.display = 'block';
    } catch (error) {
        console.error('Failed to load config:', error);
    }
}

function closeConfigModal() {
    document.getElementById('configModal').style.display = 'none';
}

async function saveConfig() {
    const config = {
        CONFLUENCE_URL: document.getElementById('config_confluence_url').value.trim(),
        CONFLUENCE_USERNAME: document.getElementById('config_confluence_username').value.trim(),
        CONFLUENCE_API_TOKEN: document.getElementById('config_confluence_token').value.trim(),
        CONFLUENCE_SPACES: document.getElementById('config_confluence_spaces').value.trim(),
        
        OPENWEBUI_URL: document.getElementById('config_openwebui_url').value.trim(),
        OPENWEBUI_API_KEY: document.getElementById('config_openwebui_key').value.trim(),
        OPENWEBUI_KB_ID: document.getElementById('config_openwebui_kb_id').value.trim(),
        
        MAX_TABLE_ROWS_PER_CHUNK: document.getElementById('config_max_table_rows').value,
        UPLOAD_TABLES_AS_CSV: document.getElementById('config_upload_csv').value,
        FALLBACK_FRAGMENT_CHARS: document.getElementById('config_fallback_chars').value,
        
        CHECKPOINT_PATH: '/data/openwebui_ingest_progress.json',
        CHECKPOINT_INTERVAL_SEC: '300'
    };
    
    try {
        const result = await apiCall('/api/config', 'POST', config);
        showToast(result.message, 'success');
        closeConfigModal();
        
        // Update spaces input if configured
        if (config.CONFLUENCE_SPACES) {
            document.getElementById('spaces').value = config.CONFLUENCE_SPACES;
        }
        if (config.OPENWEBUI_KB_ID) {
            document.getElementById('kb_id').value = config.OPENWEBUI_KB_ID;
        }
    } catch (error) {
        console.error('Failed to save config:', error);
    }
}

async function loadConfig() {
    try {
        const config = await apiCall('/api/config');
        
        // Pre-fill control panel
        if (config.CONFLUENCE_SPACES) {
            document.getElementById('spaces').value = config.CONFLUENCE_SPACES;
        }
        if (config.OPENWEBUI_KB_ID) {
            document.getElementById('kb_id').value = config.OPENWEBUI_KB_ID;
        }
    } catch (error) {
        console.error('Failed to load config:', error);
    }
}

// Toast notification
function showToast(message, type = 'success') {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = `toast ${type}`;
    toast.style.display = 'flex';
    
    setTimeout(() => {
        toast.style.display = 'none';
    }, 3000);
}

// Close modal on outside click
window.onclick = function(event) {
    const modal = document.getElementById('configModal');
    if (event.target === modal) {
        closeConfigModal();
    }
}

// Periodic status refresh
setInterval(loadStatus, 10000); // Every 10 seconds
