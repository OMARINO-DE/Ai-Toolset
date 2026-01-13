FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies (add curl for healthcheck)
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the applications
COPY crawl4openwebui.py .
COPY webui.py .
COPY templates/ ./templates/
COPY static/ ./static/

# Create directory for checkpoint files
RUN mkdir -p /data

# Set environment variables
ENV PYTHONUNBUFFERED=1

# Default command (can be overridden)
CMD ["python", "webui.py"]
