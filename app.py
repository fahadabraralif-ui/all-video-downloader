"""
All Video Downloader - backend
Flask + yt-dlp. Facebook, Instagram, TikTok, YouTube (up to 4K/8K), Twitter/X and 1000+ sites.
"""
import os
import re
import shutil
import threading
import time
import uuid
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.networking.impersonate import ImpersonateTarget
from flask import Flask, jsonify, request, send_file

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
COOKIES_FILE = os.path.join(BASE_DIR, "cookies.txt")   # optional, Netscape format
FILE_TTL_SECONDS = 30 * 60           # prepared files are deleted after 30 minutes
MAX_FILESIZE = 2 * 1024 ** 3         # 2 GB per stream
MAX_QUALITY_OPTIONS = 7
MAX_PARALLEL_DOWNLOADS = int(os.environ.get("MAX_PARALLEL_DOWNLOADS", 3))

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static", static_url_path="")
download_slots = threading.BoundedSemaphore(MAX_PARALLEL_DOWNLOADS)

URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
TOKEN_RE = re.compile(r"^[a-f0-9]{32}$")
YOUTUBE_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")
# Sites that block plain HTTP clients; requests are sent with a real browser's TLS fingerprint
IMPERSONATE_HOSTS = ("tiktok.com", "instagram.com", "threads.net", "threads.com",
                     "vimeo.com", "x.com", "twitter.com", "pinterest.com", "snapchat.com")


# ----------------------------------------------------------------- helpers
def is_valid_url(url: str) -> bool:
    return bool(url) and len(url) < 2048 and bool(URL_RE.match(url))


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def host_in(url: str, domains) -> bool:
    h = host_of(url)
    return any(h == d or h.endswith("." + d) for d in domains)


def is_youtube(url: str) -> bool:
    return host_in(url, YOUTUBE_HOSTS)


def base_opts(url: str) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "windowsfilenames": True,
        "retries": 5,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 4,
        # Block the "generic" extractor so the server can't be used to fetch arbitrary URLs
        "allowed_extractors": ["default", "-generic"],
        # JS runtimes used to solve YouTube's signature challenges (needed for HD formats)
        "js_runtimes": {"deno": {"path": None}, "node": {"path": None}},
    }
    if not host_in(url, ("tiktok.com",)):
        # At equal resolution prefer H.264 + AAC: plays on every phone/PC/TV.
        # (Not for TikTok, where it could pick the watermarked version.)
        opts["format_sort"] = ["vcodec:h264", "acodec:aac"]
    if host_in(url, IMPERSONATE_HOSTS):
        opts["impersonate"] = ImpersonateTarget.from_str("chrome")
    if os.path.isfile(COOKIES_FILE):
        opts["cookiefile"] = COOKIES_FILE
    return opts


def video_format_spec(h: int) -> str:
    # exact height first, then anything up to that height, then whatever exists
    return (f"bv*[height={h}]+ba/b[height={h}]/"
            f"bv*[height<={h}]+ba/b[height<={h}]/b")


def clean_error(err: Exception) -> str:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(err))
    msg = msg.replace("ERROR:", "").strip()
    low = msg.lower()
    if "unsupported url" in low:
        return "This link is not supported. Please check the URL and try again."
    if "private" in low or "login" in low or "cookies" in low or "sign in" in low:
        return "This video is private or requires login. Only public videos can be downloaded."
    if "larger than max-filesize" in low:
        return "This video is too large to download (limit 2 GB)."
    if "http error 403" in low or "http error 429" in low:
        return "The site temporarily blocked our request. Please try again in a few minutes."
    if "not available" in low or "unavailable" in low:
        return "This video is unavailable (deleted, private or region-blocked)."
    return msg[:300] or "Could not process this link."


def quality_label(h: int) -> str:
    if h >= 4320:
        return f"{h}p (8K)"
    if h >= 2160:
        return f"{h}p (4K)"
    if h >= 1440:
        return f"{h}p (2K)"
    if h >= 1080:
        return f"{h}p (Full HD)"
    if h >= 720:
        return f"{h}p (HD)"
    return f"{h}p (SD)"


def has_video(f):
    return f.get("vcodec") not in (None, "none")


def has_audio(f):
    return f.get("acodec") not in (None, "none")


def size_of(fmt: dict):
    if not fmt:
        return None
    parts = fmt.get("requested_formats") or [fmt]
    total = 0
    for p in parts:
        s = p.get("filesize") or p.get("filesize_approx")
        if not s:
            return None
        total += s
    return int(total)


def pick(ydl, formats, spec):
    """Run yt-dlp's own format selector to see exactly what a spec would download."""
    try:
        selector = ydl.build_format_selector(spec)
        ctx = {
            "formats": formats,
            "has_merged_format": any(has_video(f) and has_audio(f) for f in formats),
            "incomplete_formats": False,
        }
        return next(iter(selector(ctx)), None)
    except Exception:
        return None


def build_options(ydl, info: dict) -> list:
    formats = info.get("formats") or []
    heights = sorted({f["height"] for f in formats if f.get("height") and has_video(f)}, reverse=True)

    options = []
    for h in heights[:MAX_QUALITY_OPTIONS]:
        chosen = pick(ydl, formats, video_format_spec(h))
        options.append({
            "id": f"v{h}",
            "label": quality_label(h),
            "type": "video",
            "ext": "mp4",
            "fps": (chosen or {}).get("fps"),
            "size": size_of(chosen),
        })

    if not options and (formats or info.get("url")):
        chosen = pick(ydl, formats, "bv*+ba/b") if formats else None
        options.append({"id": "best", "label": "Best quality", "type": "video",
                        "ext": "mp4", "fps": None, "size": size_of(chosen)})

    if any(has_audio(f) for f in formats) or not formats:
        duration = info.get("duration")
        options.append({"id": "mp3", "label": "Audio only (320kbps)", "type": "audio",
                        "ext": "mp3", "fps": None,
                        "size": int(duration * 40_000) if duration else None})  # 320 kbps = 40 KB/s
    if options and options[0]["type"] == "video" and options[0]["id"] != "best":
        options[0]["best"] = True
    return options


def ydl_opts_for(url: str, option: str, outdir: str):
    opts = base_opts(url)
    opts.update({
        "outtmpl": os.path.join(outdir, "%(title).80B [%(id)s].%(ext)s"),
        "max_filesize": MAX_FILESIZE,
        "merge_output_format": "mp4",
    })
    if option == "mp3":
        opts["format"] = "ba/b"
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "320",
        }]
        opts.pop("merge_output_format")
    elif option == "best":
        opts["format"] = "bv*+ba/b"
    else:
        m = re.fullmatch(r"v(\d{2,4})", option or "")
        if not m:
            return None
        opts["format"] = video_format_spec(int(m.group(1)))
    return opts


def cleanup_loop():
    while True:
        now = time.time()
        for name in os.listdir(DOWNLOAD_DIR):
            path = os.path.join(DOWNLOAD_DIR, name)
            try:
                if now - os.path.getmtime(path) > FILE_TTL_SECONDS:
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass
        time.sleep(300)


# ------------------------------------------------------------------ routes
@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.post("/api/info")
def api_info():
    url = ((request.get_json(silent=True) or {}).get("url") or "").strip()
    if not is_valid_url(url):
        return jsonify(error="Please enter a valid video URL (starting with http:// or https://)."), 400

    try:
        with yt_dlp.YoutubeDL(base_opts(url)) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist":
                entries = [e for e in (info.get("entries") or []) if e]
                if not entries:
                    return jsonify(error="No downloadable video found at this link."), 400
                info = entries[0]
            options = build_options(ydl, info)
    except Exception as e:  # yt-dlp raises many error types
        return jsonify(error=clean_error(e)), 400

    return jsonify(
        title=info.get("title") or "Untitled video",
        thumbnail=info.get("thumbnail"),
        duration=info.get("duration"),
        uploader=info.get("uploader") or info.get("channel"),
        platform=info.get("extractor_key") or info.get("extractor"),
        url=info.get("webpage_url") or url,
        options=options,
    )


@app.post("/api/prepare")
def api_prepare():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    option = (data.get("option") or "").strip()
    if not is_valid_url(url):
        return jsonify(error="Invalid URL."), 400

    token = uuid.uuid4().hex
    job_dir = os.path.join(DOWNLOAD_DIR, token)
    opts = ydl_opts_for(url, option, job_dir)
    if opts is None:
        return jsonify(error="Invalid quality option."), 400

    if not download_slots.acquire(timeout=120):
        return jsonify(error="Server is busy right now. Please try again in a minute."), 503
    os.makedirs(job_dir, exist_ok=True)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify(error=clean_error(e)), 400
    finally:
        download_slots.release()

    files = [f for f in os.listdir(job_dir) if not f.endswith((".part", ".ytdl"))]
    if not files:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify(error="Download failed (the file may exceed the 2 GB limit)."), 400

    return jsonify(token=token, filename=files[0])


@app.get("/api/file/<token>")
def api_file(token):
    if not TOKEN_RE.match(token):
        return jsonify(error="Invalid token."), 400
    job_dir = os.path.join(DOWNLOAD_DIR, token)
    if not os.path.isdir(job_dir):
        return jsonify(error="File expired. Please prepare the download again."), 404
    files = os.listdir(job_dir)
    if not files:
        return jsonify(error="File not found."), 404
    name = files[0]
    display = re.sub(r" \[[^\]]+\](?=\.\w+$)", "", name)  # drop "[id]" from filename
    return send_file(os.path.join(job_dir, name), as_attachment=True, download_name=display)


threading.Thread(target=cleanup_loop, daemon=True).start()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, threaded=True)
