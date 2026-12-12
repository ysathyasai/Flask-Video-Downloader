<div align="center">

# Flask Video Downloader

**A local-first media downloader with a clean web UI.**

Download videos, audio, and playlists on your own computer or Android device
with Flask and yt-dlp.

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![yt--dlp](https://img.shields.io/badge/yt--dlp-supported-FF0000?style=for-the-badge)](https://github.com/yt-dlp/yt-dlp)
[![License](https://img.shields.io/badge/License-MIT-2EA44F?style=for-the-badge)](LICENSE)

</div>

> [!NOTE]
> A local-first downloader for Windows, macOS, Linux, and Android through Termux.

> [!CAUTION]
> **⚠️ Disclaimer:** This tool is intended for educational purposes only.
> Downloading copyrighted content without permission may violate the terms of service of content providers.
> The author is not responsible for any misuse of this tool.

## 📚 Contents

- [Features](#-features)
- [Get the project](#-get-the-project)
- [Install the tools](#-install-the-tools)
  - [Windows](#-windows)
  - [macOS](#-macos)
  - [Linux](#-linux)
  - [Android with Termux](#-android-with-termux)
- [Quick start](#-quick-start)
- [Optional `yt` shortcut](#optional-yt-shortcut)
- [Playlists](#playlists)
- [YouTube cookies](#youtube-cookies)
- [Download locations](#download-locations)
- [Troubleshooting](#troubleshooting)
- [Project layout](#project-layout)
- [License](#license)

# ✨ Features

- Download individual videos or complete playlists.
- Prefer the highest available resolution at or below your choice. When only
  higher resolutions are available, use the nearest higher one. Without
  FFmpeg, resolution selection considers combined video-and-audio formats.
- Extract audio as MP3.
- Download English subtitles when available.
- Show live progress and provide browser download links.
- Keep downloaded files on the local device.
- Allow one active job at a time to protect temporary files.

## 📥 Get the project

Install Git if it is not already available, then clone the repository:

```text
git clone https://github.com/ysathyasai/Flask-Video-Downloader.git
cd Flask-Video-Downloader
```

Run the remaining commands from inside this project folder.

## 🧰 Install the tools

For direct Python execution, install Python, Node.js, and FFmpeg. Docker users
only need Docker because the image includes Node.js and FFmpeg.

```text
node --version
ffmpeg -version
ffprobe -version
```

### 🪟 Windows

```powershell
winget install Python.Python.3.11
winget install OpenJS.NodeJS
winget install Gyan.FFmpeg.Shared
```

Open a new PowerShell window after installation.

### 🍎 macOS

Install [Homebrew](https://brew.sh/), then run:

```bash
brew install python node ffmpeg
```

### 🐧 Linux

On Ubuntu or Debian:

```bash
sudo apt update
sudo apt install python3 python3-venv nodejs ffmpeg
```

### 📱 Android with Termux

Install Termux from [F-Droid](https://f-droid.org/en/packages/com.termux/) or
[the official releases](https://github.com/termux/termux-app/releases), then:

```bash
pkg update
pkg install python ffmpeg nodejs git
termux-setup-storage
```

Then follow [Quick start](#-quick-start). Termux opens the local page
automatically. Downloads are saved to
`~/storage/shared/Download`.

## 🚀 Quick start

Choose one method after installing the required tools.

### 🐳 Option A: Docker

From the project folder, run:

```powershell
docker compose up --build -d
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Stop the app with:

```powershell
docker compose down
```

The project folder is mounted into the container, so downloads are written to
`downloads/` on your computer and local cookie files remain available.

### 🐍 Option B: Run with Python

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

macOS, Linux, or Termux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).
Direct Python and the supplied Compose setup accept connections from this
device only. The app has no sign-in or separate user sessions; do not publish
it to the internet.

## Optional `yt` shortcut

You can create a permanent `yt` command that starts Docker and opens the app.
Run the appropriate block once from the project folder, then restart your shell.

### Windows PowerShell

```powershell
$project = (Get-Location).Path
$profileDir = Split-Path -Parent $PROFILE
New-Item -ItemType Directory -Force $profileDir | Out-Null
@"
function yt {
    docker compose -f '$project\compose.yaml' up --build -d
    if (`$LASTEXITCODE -eq 0) { Start-Process 'http://127.0.0.1:5000' }
}
"@ | Add-Content $PROFILE
```

### macOS/Linux Bash or Zsh

```bash
PROJECT_DIR="$PWD"
for PROFILE in "$HOME/.bashrc" "$HOME/.zshrc"; do
  printf '\nexport YT_DOWNLOADER_DIR=%q\nyt() { docker compose -f "$YT_DOWNLOADER_DIR/compose.yaml" up --build -d && (command -v open >/dev/null 2>&1 && open http://127.0.0.1:5000 || command -v xdg-open >/dev/null 2>&1 && xdg-open http://127.0.0.1:5000); }\n' "$PROJECT_DIR" >> "$PROFILE"
done
```

After restarting the shell, run:

```text
yt
```

Termux normally uses `python app.py`; Docker requires a separately configured
Docker daemon on Android.

## From submission to result

1. Open the local page, paste the media URL and choose Video or Audio (MP3).
2. Submit once. The form opens a separate progress page, which you can refresh
   without starting another download. The app handles one active job at a time.
3. When the job completes, use its file links. For a failed job, correct the
   issue and return to the form to retry.

## Playlists

Paste a playlist URL into the same URL field. The app downloads each item using
the selected quality and lists a separate download link for every completed
file. Audio mode works for playlists too. New output names include the media
source and item ID, so items with the same title but different identities
can be saved separately. Existing downloads are not renamed.

## YouTube cookies

Some videos require a signed-in browser session. Export cookies in Netscape
format while signed in to YouTube and save the file in the project root as:

```text
cookies.txt
```

The app also checks `fallback_cookies.txt`. Both files are ignored by Git. Never
commit or share them because they can provide access to your account. Cookies
can expire and may need to be exported again.

## Download locations

The web download link serves files reported by the current successful job.
It is not a browser for the Download folder or for earlier results. Files
already saved on disk can still be opened directly on your device.

Run the local route tests with `python -B -m unittest discover -s tests -v`.
They use temporary files and never contact a media provider.

- Windows, macOS, and Linux: `downloads/` in the project folder.
- Docker: the same host `downloads/` folder through the Compose mount.
- Termux: `~/storage/shared/Download`.

## Troubleshooting

**YouTube asks for sign-in:** Export a fresh Netscape-format `cookies.txt` and
place it in the project folder. Restart the app after replacing it.

**No JavaScript runtime:** Install Node.js, restart the terminal, and verify
`node --version`.

**MP3 mode needs FFmpeg and ffprobe:** Make both commands available on the
app's PATH and retry. In Video mode, the app can use a single combined format
when FFmpeg is unavailable.

**A download is already in progress:** The app allows one active job at a time
to prevent temporary files from overwriting each other.

**Port 5000 is already in use:** Stop the existing process. For Compose, you
can instead change the first port number in
`127.0.0.1:5000:5000` and open localhost with the new port. Keep the last
port number unchanged unless you also change the application's internal port.

## Project layout

```text
app.py             Flask application and downloader logic
compose.yaml       Local Docker Compose service
Dockerfile         Docker image with Node.js and FFmpeg
.dockerignore      Docker build exclusions
templates/         Web interface templates
static/            Static assets
downloads/         Local output directory
requirements.txt   Python dependencies
SETUP.md           Short setup reference
LICENSE            MIT license
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
