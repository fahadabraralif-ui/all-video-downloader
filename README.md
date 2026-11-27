# SaveAll – All Video Downloader

A high-quality video downloader site in the style of fdown.net. It supports Facebook, Instagram, TikTok, YouTube (up to 4K/8K), Twitter/X, Threads, Pinterest, Reddit, Vimeo and 1000+ other sites, powered by [yt-dlp](https://github.com/yt-dlp/yt-dlp).

## Requirements
- Python 3.10+
- **FFmpeg** on your PATH (merges HD video with its audio and converts to MP3)
- **Node.js** or Deno on your PATH (yt-dlp needs one to unlock YouTube HD/4K formats)

## Run (Windows)
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python app.py
```
Then open http://localhost:5000

Production: `.\.venv\Scripts\waitress-serve --port=5000 --threads=8 app:app`

## Deploy on Render (Docker)
The repo includes a `Dockerfile` (Python 3.12 + FFmpeg + Node 22) and a `render.yaml`.
1. In the Render dashboard, choose **New → Blueprint** and pick this GitHub repo.
2. Render builds the Dockerfile and starts the site. Every later `git push` to `main` redeploys automatically.

## Quality logic
- Every resolution the source offers is listed (8K/4K/2K/1080p/720p/...), with fps and an estimated size.
- YouTube: at the same resolution, **H.264 + AAC** is preferred so the MP4 plays on every device. 1440p/4K only exist as VP9/AV1, so those are used there.
- Video and audio are merged into a single MP4 with FFmpeg. MP3 is saved at 320 kbps.
- TikTok, Instagram, X and similar sites are requested with a Chrome browser fingerprint (curl_cffi).

## Instagram / blocked requests (cookies.txt)
Instagram often requires a login, and TikTok or Facebook sometimes block server IPs. To fix this:
1. Log in to the site in your browser with a spare account.
2. Export cookies in Netscape format with the "Get cookies.txt LOCALLY" extension.
3. Save the file as `cookies.txt` in the project folder. It is picked up automatically.

## Endpoints
| Endpoint | What it does |
|---|---|
| `POST /api/info` `{url}` | Returns the title, thumbnail, duration and all qualities |
| `POST /api/prepare` `{url, option}` | Downloads and merges on the server, then returns a token |
| `GET /api/file/<token>` | Sends the file to the browser |

Files are deleted after 30 minutes. Limits: 2 GB per file and 3 parallel downloads (set with the `MAX_PARALLEL_DOWNLOADS` env var).

## Maintenance
Sites change often, so update yt-dlp every week or two:
```powershell
.\.venv\Scripts\pip install -U "yt-dlp[default,curl-cffi]"
```

Platform logos come from [Simple Icons](https://simpleicons.org) (CC0). The trademarks belong to their owners.
