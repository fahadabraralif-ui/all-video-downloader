FROM python:3.12-slim

# Node.js (needed by yt-dlp to unlock YouTube HD/4K formats)
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node

# FFmpeg (merges HD video + audio, converts to MP3)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY static ./static

ENV PYTHONUNBUFFERED=1 \
    PORT=10000

EXPOSE 10000
CMD waitress-serve --host=0.0.0.0 --port=${PORT} --threads=8 --channel-timeout=900 app:app
