from flask import Flask, render_template, request, jsonify, send_file
from flask_socketio import SocketIO, emit
import subprocess
import json
import os
import threading
import time
from datetime import datetime
import signal

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
socketio = SocketIO(app, cors_allowed_origins="*")

# Global state
crawler_process = None
crawler_status = {
    'running': False,
    'pid': None,
    'started_at': None,
    'logs': [],
    'checkpoint': {}
}

CHECKPOINT_PATH = os.getenv('CHECKPOINT_PATH', './data/openwebui_ingest_progress.json')
ENV_FILE = '.env'

def load_env():
    """Load environment variables from .env file"""
    env_vars = {}
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, _, value = line.partition('=')
                    env_vars[key.strip()] = value.strip()
    return env_vars

def save_env(env_vars):
    """Save environment variables to .env file"""
    with open(ENV_FILE, 'w') as f:
        f.write("# Confluence Configuration\n")
        f.write(f"CONFLUENCE_URL={env_vars.get('CONFLUENCE_URL', '')}\n")
        f.write(f"CONFLUENCE_USERNAME={env_vars.get('CONFLUENCE_USERNAME', '')}\n")
        f.write(f"CONFLUENCE_API_TOKEN={env_vars.get('CONFLUENCE_API_TOKEN', '')}\n")
        f.write(f"CONFLUENCE_SPACES={env_vars.get('CONFLUENCE_SPACES', '')}\n\n")
        
        f.write("# Open WebUI Configuration\n")
        f.write(f"OPENWEBUI_URL={env_vars.get('OPENWEBUI_URL', '')}\n")
        f.write(f"OPENWEBUI_API_KEY={env_vars.get('OPENWEBUI_API_KEY', '')}\n")
        f.write(f"OPENWEBUI_KB_ID={env_vars.get('OPENWEBUI_KB_ID', '')}\n\n")
        
        f.write("# Processing Options\n")
        f.write(f"MAX_TABLE_ROWS_PER_CHUNK={env_vars.get('MAX_TABLE_ROWS_PER_CHUNK', '50')}\n")
        f.write(f"UPLOAD_TABLES_AS_CSV={env_vars.get('UPLOAD_TABLES_AS_CSV', 'true')}\n")
        f.write(f"FALLBACK_FRAGMENT_CHARS={env_vars.get('FALLBACK_FRAGMENT_CHARS', '50000')}\n\n")
        
        f.write("# Checkpoint Settings\n")
        f.write(f"CHECKPOINT_PATH={env_vars.get('CHECKPOINT_PATH', '/data/openwebui_ingest_progress.json')}\n")
        f.write(f"CHECKPOINT_INTERVAL_SEC={env_vars.get('CHECKPOINT_INTERVAL_SEC', '300')}\n")

def load_checkpoint():
    """Load checkpoint progress"""
    try:
        if os.path.exists(CHECKPOINT_PATH):
            with open(CHECKPOINT_PATH, 'r') as f:
                return json.load(f)
    except Exception as e:
        print(f"Error loading checkpoint: {e}")
    return {}

def stream_logs(process):
    """Stream logs from process to WebSocket"""
    for line in iter(process.stdout.readline, b''):
        try:
            log_line = line.decode('utf-8').strip()
            if log_line:
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                log_entry = f"[{timestamp}] {log_line}"
                crawler_status['logs'].append(log_entry)
                # Keep only last 500 lines
                if len(crawler_status['logs']) > 500:
                    crawler_status['logs'] = crawler_status['logs'][-500:]
                socketio.emit('log', {'message': log_entry})
        except Exception as e:
            print(f"Error processing log: {e}")

def monitor_checkpoint():
    """Monitor checkpoint file for progress updates"""
    last_mtime = 0
    while crawler_status['running']:
        try:
            if os.path.exists(CHECKPOINT_PATH):
                mtime = os.path.getmtime(CHECKPOINT_PATH)
                if mtime > last_mtime:
                    last_mtime = mtime
                    checkpoint = load_checkpoint()
                    crawler_status['checkpoint'] = checkpoint
                    socketio.emit('checkpoint', checkpoint)
        except Exception as e:
            print(f"Error monitoring checkpoint: {e}")
        time.sleep(2)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/config', methods=['GET'])
def get_config():
    """Get current configuration"""
    return jsonify(load_env())

@app.route('/api/config', methods=['POST'])
def save_config():
    """Save configuration"""
    try:
        env_vars = request.json
        save_env(env_vars)
        return jsonify({'success': True, 'message': 'Configuration saved successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/start', methods=['POST'])
def start_crawler():
    """Start the crawler"""
    global crawler_process, crawler_status
    
    if crawler_status['running']:
        return jsonify({'success': False, 'error': 'Crawler is already running'}), 400
    
    try:
        params = request.json or {}
        spaces = params.get('spaces', '')
        kb_id = params.get('kb_id', '')
        concurrency = params.get('concurrency', 3)
        
        # Build command
        cmd = ['python', 'crawl4openwebui.py']
        if spaces:
            cmd.extend(['--spaces', spaces])
        if kb_id:
            cmd.extend(['--kb-id', kb_id])
        cmd.extend(['--concurrency', str(concurrency)])
        
        # Start process
        env = os.environ.copy()
        env.update(load_env())
        
        crawler_process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            bufsize=1
        )
        
        crawler_status['running'] = True
        crawler_status['pid'] = crawler_process.pid
        crawler_status['started_at'] = datetime.now().isoformat()
        crawler_status['logs'] = []
        
        # Start log streaming thread
        threading.Thread(target=stream_logs, args=(crawler_process,), daemon=True).start()
        
        # Start checkpoint monitoring thread
        threading.Thread(target=monitor_checkpoint, daemon=True).start()
        
        return jsonify({
            'success': True,
            'pid': crawler_process.pid,
            'message': 'Crawler started successfully'
        })
    except Exception as e:
        crawler_status['running'] = False
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/stop', methods=['POST'])
def stop_crawler():
    """Stop the crawler"""
    global crawler_process, crawler_status
    
    if not crawler_status['running']:
        return jsonify({'success': False, 'error': 'Crawler is not running'}), 400
    
    try:
        if crawler_process:
            crawler_process.send_signal(signal.SIGTERM)
            crawler_process.wait(timeout=10)
        crawler_status['running'] = False
        crawler_status['pid'] = None
        return jsonify({'success': True, 'message': 'Crawler stopped successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/status', methods=['GET'])
def get_status():
    """Get current status"""
    checkpoint = load_checkpoint()
    return jsonify({
        'running': crawler_status['running'],
        'pid': crawler_status['pid'],
        'started_at': crawler_status['started_at'],
        'checkpoint': checkpoint
    })

@app.route('/api/logs', methods=['GET'])
def get_logs():
    """Get current logs"""
    return jsonify({'logs': crawler_status['logs']})

@app.route('/api/checkpoint/clear', methods=['POST'])
def clear_checkpoint():
    """Clear checkpoint file"""
    try:
        if os.path.exists(CHECKPOINT_PATH):
            os.remove(CHECKPOINT_PATH)
        crawler_status['checkpoint'] = {}
        return jsonify({'success': True, 'message': 'Checkpoint cleared successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/checkpoint/download', methods=['GET'])
def download_checkpoint():
    """Download checkpoint file"""
    try:
        if os.path.exists(CHECKPOINT_PATH):
            return send_file(CHECKPOINT_PATH, as_attachment=True, download_name='checkpoint.json')
        return jsonify({'success': False, 'error': 'Checkpoint file not found'}), 404
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@socketio.on('connect')
def handle_connect():
    """Handle WebSocket connection"""
    emit('status', {
        'running': crawler_status['running'],
        'pid': crawler_status['pid'],
        'started_at': crawler_status['started_at']
    })
    # Send recent logs
    for log in crawler_status['logs'][-50:]:
        emit('log', {'message': log})

if __name__ == '__main__':
    # Create data directory if it doesn't exist
    os.makedirs('./data', exist_ok=True)
    
    # Run the app
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)
