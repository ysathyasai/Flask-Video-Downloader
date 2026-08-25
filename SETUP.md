# Flask Video Downloader Setup

## Prerequisites

### Python & Dependencies
```bash
pip install -r requirements.txt
```

## Optional tools

Node.js improves YouTube extraction. FFmpeg merges separate video and audio
streams into one MP4 file. The app detects both tools at startup:

```powershell
winget install OpenJS.NodeJS
winget install Gyan.FFmpeg.Shared
```

Verify that each command is on `PATH`:

```powershell
node --version
ffmpeg -version
```

## Solving the Warnings

### Missing JavaScript runtime

Install Node.js. Without Node.js or Deno, yt-dlp may offer fewer formats or
fail on some protected videos.

### Missing FFmpeg

Install FFmpeg. Without it, the app selects a single video format instead of
requesting separate video and audio streams that need merging.

## Running the Application

```bash
python app.py
```

At startup, the app detects Node.js, Deno, and FFmpeg and adjusts yt-dlp's
format selection accordingly. It listens on `http://127.0.0.1:5000`, or the
port specified by `PORT`.

## Troubleshooting

Restart the Flask process after installing either tool so the new `PATH` is
detected.

## Video Download Quality

- **Best Format:** Auto-selects best available based on requested quality
- **Subtitle Support:** Optional subtitle download for most videos
- **Cookie Authentication:** Use cookies.txt for age-restricted or region-locked videos
