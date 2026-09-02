FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy application source code
COPY . /app

# Expose Frontend (3000) and Backend API (8000) ports
EXPOSE 3000 8000

# Make starter scripts executable
RUN chmod +x /app/start.sh /app/stop.sh

# Default container entrypoint
CMD ["bash", "-c", "./start.sh && tail -f fastapi.log frontend.log"]
