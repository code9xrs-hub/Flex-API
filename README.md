# Flex-API (MovieBox API + Built-in Video Proxy)

FastAPI service for MovieBox stream extraction, home sections & slider scraping, subtitles, and an inbuilt HTTP range-request video proxy on the same port.

## Features

- **Home Feed & Sections**: `GET /home` returns featured slider items and categorized home sections.
- **Catalog & Search**: `GET /movies`, `GET /tv-series`, `GET /search`, and `GET /search/suggest`.
- **Metadata & Episodes**: `GET /detail/{subject_id}` and `GET /episodes/{subject_id}`.
- **Streams & Subtitles**: `GET /api/stream/{subject_id}` and `GET /api/stream/{subject_id}/captions`.
- **Built-in Video & Subtitle Proxy**:
  - `GET /proxy?url=...` — Forwards `Range` requests (`206 Partial Content`), `User-Agent`, `Referer`, and CORS headers for direct browser playback and seeking.
  - `download=1` — Forces file download via `Content-Disposition`.
  - `vtt=1` — Converts `.srt` subtitles to WebVTT (`.vtt`) on the fly.
  - `GET /proxy/health` — Proxy health check endpoint.

## Run Locally

```bash
pip install -r requirements.txt
python main.py
```

Server runs on `http://localhost:8000` (API + `/proxy`).

## Deploy on Render

This repository includes `render.yaml` and `Procfile`:

- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path**: `/proxy/health`
