# VOID — YouTube Downloader

A local YouTube downloader with subtitle support. Runs entirely on your machine.

## Requirements

- Python 3.8+
- ffmpeg (required for merging video+audio and subtitle embedding)

## Setup

### 1. Install ffmpeg

**macOS:**
```bash
brew install ffmpeg
```

**Ubuntu/Debian:**
```bash
sudo apt install ffmpeg
```

**Windows:**
Download from https://ffmpeg.org/download.html and add to PATH.

### 2. Install Python deps

```bash
pip install yt-dlp flask flask-cors
```

### 3. Run the server

```bash
python server.py
```

### 4. Open the UI

Open `index.html` in your browser (double-click it, or drag into browser).

## Usage

1. Paste a YouTube URL — info loads automatically
2. Choose quality (Best / 1080p / 720p / 480p / Audio only MP3)
3. Choose subtitle language
4. Toggle subtitles on/off
5. Click DOWNLOAD
6. When done, click SAVE VIDEO and download subtitle .srt files

## Notes

- Downloaded files go into the `downloads/` folder next to server.py
- Subtitles are downloaded as .srt files (both manual and auto-generated)
- Audio-only mode downloads as MP3
- No data leaves your machine — 100% offline after install
