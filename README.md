# Video Downloader

Desktop app to download video with audio from URLs supported by [yt-dlp](https://github.com/yt-dlp/yt-dlp) (YouTube, public cloud links, HLS streams, and more). Output is **MP4 with H.264/AAC** when possible for **Windows Media Player** compatibility.

## Requirements

- Python 3.10+
- Windows, macOS, or Linux

## Install

```bash
git clone <your-repo-url>
cd VideoDownloading
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

1. Paste a video URL (**Paste** or Ctrl+V).
2. Choose the save folder (default: your system **Downloads** directory).
3. Select quality and click **Download**.

## CLI (without GUI)

```bash
yt-dlp -f "bestvideo*+bestaudio/best" -o "%(title)s.%(ext)s" "<VIDEO_URL>"
```

## How it works

Many hosts serve separate video and audio streams. The app uses **yt-dlp** to download them and **ffmpeg** (via `imageio-ffmpeg`) to merge and convert audio to **AAC** so common Windows players can play sound.

## Notes

- Public / accessible URLs only (no built-in login).
- Large files at the highest quality may take time and disk space.
- If downloads fail: `pip install -U yt-dlp imageio-ffmpeg`

## License

MIT — see [LICENSE](LICENSE) if included in the repository.
