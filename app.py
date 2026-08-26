import os
import re
import shutil
import threading
import unicodedata
from flask import Flask, request, render_template, send_file, jsonify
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
    'mode': 'video'
}

def get_effective_cookies_path(form_path=None):
    env_path = os.environ.get('YT_DLP_COOKIES_PATH')
    if env_path:
        env_path = os.path.expanduser(env_path)
        if os.path.exists(env_path):
            return env_path

    for path in (
        '/etc/secrets/cookies.txt',
        COOKIES_PATH,
        FALLBACK_COOKIES_PATH,
    ):
        if os.path.exists(path):
            return path

    if form_path and str(form_path).strip():
        form_path = os.path.expanduser(form_path)
        if os.path.exists(form_path):
            return form_path

    return None

progress_lock = threading.Lock()
download_lock = threading.Lock()
last_video_filename = None

def safe_filename(filename):
    """Return a short ASCII filename suitable for fallback file matching."""
    value = unicodedata.normalize('NFKD', filename).encode('ascii', 'ignore').decode('ascii')
    value = str(re.sub(r'[^A-Za-z0-9_.-]', '_', value))
    return value[:100]

def download_hook(d):
    with progress_lock:
        try:
            if d['status'] == 'downloading':
                percent = 0
                percent_str = d.get('_percent_str') or d.get('percent') or '0.0%'
                if isinstance(percent_str, str):
                    try:
                        percent = float(percent_str.replace('%', '').strip())
                    except ValueError:
                        percent = 0
                elif isinstance(percent_str, (int, float)):
                    percent = float(percent_str)

                total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate')
                downloaded_bytes = d.get('downloaded_bytes')
                if percent == 0 and downloaded_bytes and total_bytes:
                    try:
                        percent = float(downloaded_bytes) / float(total_bytes) * 100
                    except Exception:
                        percent = 0

                progress['percent'] = max(0, min(100, int(percent)))
                speed = d.get('speed')
                eta = d.get('eta')
                parts = [f'Downloading... {progress["percent"]}%']
                if speed:
                    parts.append(f'{speed/1024:.1f} KB/s')
                if eta is not None:
                    parts.append(f'ETA {int(eta)}s')
                progress['status'] = ' · '.join(parts)
                progress['done'] = False
            elif d['status'] == 'finished':
                progress['percent'] = 100
                progress['status'] = 'Processing file...'
                progress['done'] = False
        except Exception as e:
            progress['status'] = f"Error in hook: {e}"
            progress['done'] = True

def download_video(url, quality, download_subs, mode='video', cookies_path=None):
    """Download one media item and publish its state through ``progress``."""
    global last_video_filename
    writable_cookie_path = None
    try:
        effective_cookies = get_effective_cookies_path(cookies_path)
        runtime = next((name for name in ('node', 'deno') if shutil.which(name)), None)
        has_ffmpeg = shutil.which('ffmpeg') is not None

        if effective_cookies and effective_cookies.startswith('/etc/secrets/'):
            writable_cookie_path = os.path.join('/tmp', 'yt-dlp-cookies.txt')
            shutil.copyfile(effective_cookies, writable_cookie_path)
            os.chmod(writable_cookie_path, 0o600)
            effective_cookies = writable_cookie_path

        base_opts = {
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
            base_opts['outtmpl'] = os.path.join(DOWNLOADS_DIR, '%(title)s.%(ext)s')
            base_opts['format'] = 'bestaudio/best'
            base_opts['postprocessors'] = [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }]
            download_subs = False  # No subtitles for audio
        else:
            base_opts['outtmpl'] = os.path.join(DOWNLOADS_DIR, '%(title)s.%(ext)s')
            if has_ffmpeg:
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
                    raise RuntimeError('yt-dlp could not download this media or returned no metadata.')
                actual_filename = ydl.prepare_filename(info)
                # For audio, the file will be .mp3 after postprocessing
                audio_filename = os.path.splitext(actual_filename)[0] + '.mp3'

                if os.path.exists(audio_filename):
                    last_video_filename = audio_filename
                    with progress_lock:
                        progress['filename'] = os.path.basename(last_video_filename)
                else:
                    # Fallback search
                    title = info.get('title', 'audio')
                    safe_title = safe_filename(title)
                    files = [f for f in os.listdir(DOWNLOADS_DIR) if f.startswith(safe_title) and f.endswith('.mp3')]
                    if files:
                        last_video_filename = os.path.join(DOWNLOADS_DIR, files[0])
                        with progress_lock:
                            progress['filename'] = os.path.basename(last_video_filename)
                    else:
                        last_video_filename = None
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
                raise RuntimeError('yt-dlp returned no video metadata.')

            formats = info.get('formats', [])
            available_heights = sorted({f.get('height') for f in formats if f.get('height')}, reverse=True)

            chosen_height = None
            if requested_int is not None and available_heights:
                for h in available_heights:
                    if h <= requested_int:
                        chosen_height = h
                        break

            if chosen_height is None and available_heights:
                chosen_height = available_heights[0]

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
                progress['status'] = f"Selected quality: {progress['quality_used']}p (requested: {quality})"

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise RuntimeError('yt-dlp could not download this video or returned no metadata.')

                actual_filename = ydl.prepare_filename(info)
                video_filename = os.path.splitext(actual_filename)[0] + '.mp4'

                if os.path.exists(video_filename):
                    last_video_filename = video_filename
                    with progress_lock:
                        progress['filename'] = os.path.basename(last_video_filename)
                else:
                    title = info.get('title', 'video')
                    safe_title = safe_filename(title)
                    files = [f for f in os.listdir(DOWNLOADS_DIR) if f.startswith(safe_title) and f.endswith('.mp4')]
                    if files:
                        last_video_filename = os.path.join(DOWNLOADS_DIR, files[0])
                        with progress_lock:
                            progress['filename'] = os.path.basename(last_video_filename)
                    else:
                        last_video_filename = None

        with progress_lock:
            progress['status'] = 'Completed!'
            progress['percent'] = 100
            progress['done'] = True
            progress['error'] = ''
            if last_video_filename:
                progress['filename'] = os.path.basename(last_video_filename)
    except Exception as e:
        message = str(e)
        if 'Sign in to confirm you’re not a bot' in message or 'Sign in to confirm you are not a bot' in message:
            message = (
                'YouTube requires cookies for this video. Export a valid cookies.txt file from your browser and paste its full path in the form, or set YT_DLP_COOKIES_PATH. '
                'See https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies'
            )
        elif 'The page needs to be reloaded' in message:
            message = (
                'YouTube rejected the cookie session. Export a fresh cookies.txt file while signed in to YouTube, replace the Render Secret File, and redeploy.'
            )
        with progress_lock:
            progress['status'] = "Error"
            progress['done'] = True
            progress['error'] = message
    finally:
        if writable_cookie_path:
            try:
                os.remove(writable_cookie_path)
            except OSError:
                pass
        download_lock.release()

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        url = request.form.get("url")
        quality = request.form.get("quality")
        download_subs = request.form.get("subs") is not None
        mode = request.form.get("mode", "video")
        cookies_path = request.form.get("cookies")

        if not download_lock.acquire(blocking=False):
            with progress_lock:
                progress['status'] = 'A download is already in progress.'
            return render_template("progress.html")

        with progress_lock:
            progress['status'] = 'Starting...'
            progress['percent'] = 0
            progress['done'] = False
            progress['error'] = ''
            progress['quality_requested'] = quality
            progress['quality_used'] = None
            progress['filename'] = None
            progress['mode'] = mode

        threading.Thread(target=download_video, args=(url, quality, download_subs, mode, cookies_path), daemon=True).start()

        return render_template("progress.html")

    return render_template("index.html")

@app.route("/progress")
def progress_status():
    with progress_lock:
        return jsonify(progress)

@app.route("/download/<path:filename>")
def download_file(filename):
    # Securely point to the file directly inside your downloads directory
    target_file = os.path.join(DOWNLOADS_DIR, filename)
    
    if os.path.exists(target_file):
        return send_file(target_file, as_attachment=True)
    else:
        return f"File '{filename}' not found on the server.", 404

if __name__ == "__main__":
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)
    
    # Only try to open Termux browser if running locally inside Termux
    if os.path.exists('/data/data/com.termux'):
        os.system("termux-open-url http://127.0.0.1:5000/")
    
    # Dynamically bind to the cloud provider's port, or default to 5000 locally
    port = int(os.environ.get("PORT", 5000))
    
    # debug=True can cause threading/hook loops on some production platforms; 
    # turn it off if you encounter strange background issues on Render.
    app.run(host="0.0.0.0", port=port, debug=False)
