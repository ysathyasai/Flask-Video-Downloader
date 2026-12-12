# Local Setup

## Get the project

Install Git if needed, then clone the repository:

```text
git clone https://github.com/ysathyasai/Flask-Video-Downloader.git
cd Flask-Video-Downloader
```

Run the commands below from the project folder.

## Install

Install Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

For best YouTube format support, install Node.js. FFmpeg is needed to merge
separate video and audio streams. MP3 conversion requires both the
`ffmpeg` and `ffprobe` executables on the app’s PATH.

```powershell
winget install OpenJS.NodeJS
winget install Gyan.FFmpeg.Shared
```

Restart PowerShell after installing either tool, then verify:

```powershell
node --version
ffmpeg -version
ffprobe -version
```

## Run

From the project directory:

```powershell
python app.py
```

Open http://127.0.0.1:5000 in your browser. This listener is local to your device.

Downloads are saved to the project's `downloads` folder. On Termux, the app
uses `~/storage/shared/Download` instead.

## YouTube Cookies

If YouTube asks for sign-in verification, export cookies in Netscape format
while signed in to YouTube and place the file at:

```text
cookies.txt
```

The file is ignored by Git. Never commit or share it. A fresh export may be
needed when YouTube invalidates the session.

## Run with Docker

Install Docker Desktop, then run this single command from the project folder:

```powershell
docker compose up --build
```

Open http://127.0.0.1:5000. Compose publishes the port only on host localhost.
The project folder is mounted into the container,
so downloads and local cookies remain on your computer. Stop the app with
`Ctrl+C`, then remove the stopped container with:

```powershell
docker compose down
```

## Optional `yt` shortcut

Run the appropriate command once from the project folder to add `yt` to your
shell profile.

**Windows PowerShell:**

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

**macOS/Linux Bash or Zsh:**

```bash
PROJECT_DIR="$PWD"
for PROFILE in "$HOME/.bashrc" "$HOME/.zshrc"; do
	printf '\nexport YT_DOWNLOADER_DIR=%q\nyt() { docker compose -f "$YT_DOWNLOADER_DIR/compose.yaml" up --build -d && (command -v open >/dev/null 2>&1 && open http://127.0.0.1:5000 || command -v xdg-open >/dev/null 2>&1 && xdg-open http://127.0.0.1:5000); }\n' "$PROJECT_DIR" >> "$PROFILE"
done
```

Restart your shell, then run `yt`. Termux normally uses `python app.py` unless
Docker is configured separately.