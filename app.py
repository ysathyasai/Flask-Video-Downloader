import math
import os
import shutil
import threading
from urllib.parse import urlsplit
from flask import Flask, abort, request, render_template, send_from_directory, jsonify, redirect, url_for
import yt_dlp

app = Flask(__name__)
REPO_ROOT = os.path.abspath(os.path.dirname(__file__))

if os.path.exists('/data/data/com.termux'):
    DOWNLOADS_DIR = os.path.expanduser("~/storage/shared/Download")
else:
    DOWNLOADS_DIR = os.path.join(REPO_ROOT, "downloads")

COOKIES_PATH = os.path.join(REPO_ROOT, 'cookies.txt')
FALLBACK_COOKIES_PATH = os.path.join(REPO_ROOT, 'fallback_cookies.txt')

progress = {
    'status': 'Waiting...',
    'percent': 0,
    'done': False,
    'error': '',
    'quality_requested': None,
    'quality_used': None,
    'filename': None,
    'filenames': [],
    'mode': 'video'
}

def get_effective_cookies_path():
    """Only check the server’s fixed local configuration."""
    for path in (
        COOKIES_PATH,
        FALLBACK_COOKIES_PATH,
    ):
        if os.path.exists(path):
            return path

    return None

progress_lock = threading.Lock()
download_lock = threading.Lock()
last_video_filename = None

def downloaded_files(info, ydl, converted_extension=None):
    """Return distinct regular output files in playlist order."""
    entries = info.get('entries') if info.get('_type') == 'playlist' else [info]
    files = []
    seen = set()
    for entry in entries or []:
        if not entry:
            continue
        output = ydl.prepare_filename(entry)
        if not output:
            continue
        if converted_extension:
            output = os.path.splitext(output)[0] + converted_extension
        output_key = os.path.normcase(os.path.normpath(output))
        if output_key not in seen and os.path.isfile(output) and not os.path.islink(output):
            seen.add(output_key)
            files.append(output)
    return files

def nonnegative_number(value):
    """Treat missing, non-finite, and negative telemetry as unknown."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def download_percentage(event):
    formatted = event.get('_percent_str')
    if isinstance(formatted, str):
        formatted = formatted.strip().removesuffix('%')
    for value in (formatted, event.get('percent')):
        percent = nonnegative_number(value)
        if percent is not None:
            return int(min(100, percent))

    downloaded = nonnegative_number(event.get('downloaded_bytes'))
    if downloaded is not None:
        for key in ('total_bytes', 'total_bytes_estimate'):
            total = nonnegative_number(event.get(key))
            if total:
                return int(min(downloaded, total) / total * 100)
    return None


def download_hook(d):
    with progress_lock:
        if d.get('status') == 'downloading':
            percent = download_percentage(d)
            if percent is not None:
                progress['percent'] = percent
            speed = nonnegative_number(d.get('speed'))
            eta = nonnegative_number(d.get('eta'))
            parts = [f'Downloading... {progress["percent"]}%']
            if speed:
                parts.append(f'{speed / 1024:.1f} KB/s')
            if eta is not None:
                parts.append(f'ETA {int(eta)}s')
            progress['status'] = ' · '.join(parts)
            progress['done'] = False
        elif d.get('status') == 'finished':
            progress.update(percent=100, status='Processing file...', done=False)

def select_video_height(formats, requested, can_merge):
    """Choose the best eligible height under the request, or the nearest above it."""
    heights = set()
    for entry in formats or []:
        if not isinstance(entry, dict) or entry.get('vcodec') == 'none':
            continue
        if not can_merge and entry.get('acodec') == 'none':
            continue
        height = entry.get('height')
        if type(height) is int and height > 0:
            heights.add(height)
    if not heights:
        return None
    if requested is None:
        return max(heights)
    return max((height for height in heights if height <= requested), default=min(heights))


class DownloadResultError(Exception):
    """An application-controlled message suitable for the progress page."""


def download_video(url, quality, download_subs, mode='video'):
    """Download one media item and publish its state through ``progress``."""
    global last_video_filename
    try:
        effective_cookies = get_effective_cookies_path()
        runtime = next((name for name in ('node', 'deno') if shutil.which(name)), None)
        has_ffmpeg = shutil.which('ffmpeg') is not None

        base_opts = {
            'outtmpl': os.path.join(DOWNLOADS_DIR, '%(title)s [%(extractor_key)s-%(id)s].%(ext)s'),
            'progress_hooks': [download_hook],
            'quiet': False,
            'no_warnings': False,
            'progress_with_newline': False,
            'ignoreerrors': False,
        }

        if runtime:
            base_opts['js_runtimes'] = {runtime: {}}
        if effective_cookies:
            base_opts['cookiefile'] = effective_cookies

        if mode == 'audio':
            base_opts['format'] = 'bestaudio/best'
            base_opts['postprocessors'] = [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }]
            download_subs = False  # No subtitles for audio
        elif has_ffmpeg:
            base_opts['merge_output_format'] = 'mp4'

        with progress_lock:
            progress['quality_requested'] = quality
            progress['mode'] = mode

        os.makedirs(DOWNLOADS_DIR, exist_ok=True)

        if mode == 'audio':
            with progress_lock:
                progress['quality_used'] = 'Best Available'
                progress['status'] = 'Extracting best audio...'

            if download_subs:
                base_opts.update({
                    'writesubtitles': True,
                    'writeautomaticsub': True,
                    'subtitleslangs': ['en.*'],
                    'embedsubtitles': True,
                })

            with yt_dlp.YoutubeDL(base_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise DownloadResultError('No metadata was returned for the requested audio.')
                files = downloaded_files(info, ydl, '.mp3')
                if not files:
                    raise DownloadResultError('The download finished without creating an audio file.')
                last_video_filename = files[-1]
                with progress_lock:
                    progress['filenames'] = [os.path.basename(path) for path in files]
                    progress['filename'] = os.path.basename(last_video_filename)
        else:
            requested_int = None
            try:
                requested_int = int(quality) if quality is not None else None
            except Exception:
                requested_int = None

            probe_opts = {
                **base_opts,
                'quiet': True,
                'no_warnings': True,
            }
            with yt_dlp.YoutubeDL(probe_opts) as ydl_probe:
                info = ydl_probe.extract_info(url, download=False)
            if not info:
                raise DownloadResultError('No metadata was returned for the requested video.')

            is_playlist = info.get('_type') == 'playlist'
            probe_info = next((entry for entry in info.get('entries', []) if entry), info) if is_playlist else info
            chosen_height = select_video_height(probe_info.get('formats'), requested_int, has_ffmpeg)

            if has_ffmpeg:
                if chosen_height:
                    format_selector = f"bestvideo[height<={chosen_height}]+bestaudio/best[height<={chosen_height}]"
                else:
                    format_selector = 'bestvideo+bestaudio/best'
            else:
                if chosen_height:
                    format_selector = f"best[height<={chosen_height}]"
                else:
                    format_selector = 'best'

            ydl_opts = base_opts.copy()
            ydl_opts['format'] = format_selector

            if download_subs:
                ydl_opts.update({
                    'writesubtitles': True,
                    'writeautomaticsub': True,
                    'subtitleslangs': ['en.*'],
                    'embedsubtitles': True,
                })

            with progress_lock:
                progress['quality_used'] = str(chosen_height) if chosen_height else 'best'
                progress['status'] = (
                    f"Selecting video up to {chosen_height}p."
                    if chosen_height else "Selecting video quality automatically."
                )

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise DownloadResultError('No metadata was returned for the requested video.')
                files = downloaded_files(info, ydl)
                if not files:
                    raise DownloadResultError('The download finished without creating a video file.')
                last_video_filename = files[-1]
                with progress_lock:
                    progress['filenames'] = [os.path.basename(path) for path in files]
                    progress['filename'] = os.path.basename(last_video_filename)

        with progress_lock:
            progress['status'] = 'Completed!'
            progress['percent'] = 100
            progress['done'] = True
            progress['error'] = ''
            if last_video_filename:
                progress['filename'] = os.path.basename(last_video_filename)
    except Exception as error:
        if isinstance(error, DownloadResultError):
            message = str(error)
        else:
            app.logger.warning("Download worker failed (%s)", type(error).__name__)
            message = "The download could not be completed. Check the URL and try again."
        with progress_lock:
            progress.update(status="Error", done=True, error=message, filename=None, filenames=[])
    finally:
        download_lock.release()

QUALITY_OPTIONS = {
    "2160": "4K", "1440": "2K", "1080": "1080p", "720": "720p",
    "480": "480p", "360": "360p",
}
DEFAULT_QUALITY = next(iter(QUALITY_OPTIONS))
DOWNLOAD_MODES = ("video", "audio")


def render_download_form(url="", mode="video", quality=DEFAULT_QUALITY, subs=False, errors=None):
    return render_template(
        "index.html", url=url, mode=mode, quality=quality, subs=subs,
        quality_options=QUALITY_OPTIONS, errors=errors or {},
    )


def complete_media_url(url):
    if not url or any(c.isspace() or ord(c) < 32 for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        return False


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        url = request.form.get("url", "").strip()
        quality = request.form.get("quality", DEFAULT_QUALITY)
        download_subs = request.form.get("subs") is not None
        mode = request.form.get("mode", "video")

        errors = {}
        if not complete_media_url(url):
            errors["url"] = "Enter a complete HTTP or HTTPS media URL."
        if mode not in DOWNLOAD_MODES:
            errors["mode"] = "Choose Video or Audio."
            mode = "video"
        if quality not in QUALITY_OPTIONS:
            errors["quality"] = "Choose a listed video quality."
            quality = DEFAULT_QUALITY
        if errors:
            return render_download_form(url, mode, quality, download_subs, errors), 400

        if mode == "audio" and not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
            errors["mode"] = (
                "MP3 conversion needs FFmpeg and ffprobe. Install both on the server, "
                "or switch to Video."
            )
            return render_download_form(url, mode, quality, download_subs, errors), 503

        if not download_lock.acquire(blocking=False):
            return render_template(
                "progress.html",
                submission_notice="A download is already running. No second job was started.",
            ), 409

        with progress_lock:
            progress['status'] = 'Starting...'
            progress['percent'] = 0
            progress['done'] = False
            progress['error'] = ''
            progress['quality_requested'] = quality
            progress['quality_used'] = None
            progress['filename'] = None
            progress['filenames'] = []
            progress['mode'] = mode

        try:
            worker = threading.Thread(
                target=download_video, args=(url, quality, download_subs, mode), daemon=True
            )
            worker.start()
        except Exception:
            try:
                with progress_lock:
                    progress.update(status="Error", done=True, error="Could not start the download. Please try again.")
            finally:
                download_lock.release()
            return render_template("progress.html"), 503

        return redirect(url_for("job_page"), code=303)

    return render_download_form()

@app.get("/job")
def job_page():
    with progress_lock:
        has_job = progress["status"] != "Waiting..."
    if not has_job:
        return redirect(url_for("index"))
    return render_template("progress.html")

@app.route("/progress")
def progress_status():
    with progress_lock:
        return jsonify(progress)

@app.route("/download/<filename>")
def download_file(filename):
    # Only the finished job's published outputs can be downloaded.
    with progress_lock:
        if not progress.get("done") or progress.get("error") or filename not in progress.get("filenames", ()):
            abort(404)

    # A request only selects an enumerated result; it never supplies a file path.
    try:
        with os.scandir(DOWNLOADS_DIR) as entries:
            match = next((entry for entry in entries
                          if entry.name == filename and entry.is_file(follow_symlinks=False)), None)
    except OSError:
        abort(404)
    if match is None:
        abort(404)
    return send_from_directory(DOWNLOADS_DIR, match.name, as_attachment=True)


if __name__ == "__main__":
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)
    
    # Only try to open Termux browser if running locally inside Termux
    if os.path.exists('/data/data/com.termux'):
        os.system("termux-open-url http://127.0.0.1:5000/")
    
    host = os.environ.get("DOWNLOADER_BIND_HOST") or "127.0.0.1"
    app.run(host=host, port=5000, debug=False)
