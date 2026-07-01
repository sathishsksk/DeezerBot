FROM python:3.10-slim

WORKDIR /app

# Install system dependencies (if any – deezer-downloader uses ffmpeg for some conversions, but not strictly required for mp3)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Expose the health check port
EXPOSE ${PORT:-8000}

CMD ["python", "bot.py"]