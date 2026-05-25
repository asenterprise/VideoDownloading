"""Download video/audio streams via yt-dlp."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import yt_dlp

ProgressCallback = Callable[[dict], None]

# Always merge separate video+audio streams; convert to AAC after download.
def _format_preset(max_height: int | None) -> str:
    if max_height is None:
        return "bestvideo*+bestaudio/best"
    return (
        f"bestvideo*[height<={max_height}]+bestaudio/"
        f"best[height<={max_height}][acodec!=none]/best"
    )


QUALITY_PRESETS: dict[str, str] = {
    "Best quality": _format_preset(None),
    "1080p": _format_preset(1080),
    "720p": _format_preset(720),
    "480p": _format_preset(480),
    "360p": _format_preset(360),
}

_PARTIAL_SUFFIX = re.compile(r"\.f\d+\.[a-z0-9]+$", re.I)
_AUDIO_CODEC_RE = re.compile(r"Audio:\s*(\w+)", re.I)


@dataclass
class DownloadResult:
    filepath: Path
    title: str


def _resolve_ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _require_ffmpeg() -> str:
    ffmpeg = _resolve_ffmpeg()
    if not ffmpeg:
        raise RuntimeError(
            "ffmpeg is required to merge video and audio. "
            "Run: pip install imageio-ffmpeg"
        )
    return ffmpeg


def _probe_media(filepath: Path, ffmpeg: str) -> str:
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(filepath)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stderr


def _has_audio_track(probe: str) -> bool:
    return "Audio:" in probe


def _audio_codec(probe: str) -> str | None:
    match = _AUDIO_CODEC_RE.search(probe)
    return match.group(1).lower() if match else None


def _ensure_aac_audio(filepath: Path, ffmpeg: str) -> Path:
    """Re-mux audio to AAC for Windows Media Player (Opus-in-MP4 is not supported)."""
    probe = _probe_media(filepath, ffmpeg)
    if _audio_codec(probe) == "aac":
        return filepath

    temp = filepath.with_name(f"{filepath.stem}.wmp{filepath.suffix}")
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(filepath),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(temp),
        ],
        check=True,
        capture_output=True,
    )
    filepath.unlink()
    temp.rename(filepath)
    return filepath


def _resolve_output_path(
    ydl: yt_dlp.YoutubeDL, info: dict, output_dir: Path
) -> Path:
    downloads = info.get("requested_downloads") or []
    for item in reversed(downloads):
        fp = item.get("filepath")
        if fp and Path(fp).exists() and not _PARTIAL_SUFFIX.search(fp):
            return Path(fp)

    base = Path(ydl.prepare_filename(info))
    candidates: list[Path] = []

    if base.exists():
        candidates.append(base)
    mp4 = base.with_suffix(".mp4")
    if mp4.exists():
        candidates.append(mp4)

    for path in output_dir.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".mp4", ".mkv", ".webm", ".m4a"}:
            continue
        if _PARTIAL_SUFFIX.search(path.name):
            continue
        if path.name.endswith((".part", ".ytdl")):
            continue
        candidates.append(path)

    if not candidates:
        raise FileNotFoundError("Downloaded file not found")

    candidates = sorted(set(candidates), key=lambda p: p.stat().st_mtime, reverse=True)
    mp4_files = [p for p in candidates if p.suffix.lower() == ".mp4"]
    return mp4_files[0] if mp4_files else candidates[0]


def list_formats(url: str) -> list[str]:
    opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    ffmpeg = _resolve_ffmpeg()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if not info:
            return []
        lines: list[str] = []
        for fmt in info.get("formats") or []:
            fid = fmt.get("format_id", "?")
            ext = fmt.get("ext", "?")
            res = fmt.get("resolution") or fmt.get("format_note") or "?"
            vcodec = fmt.get("vcodec") or "none"
            acodec = fmt.get("acodec") or "none"
            note = fmt.get("format_note") or ""
            lines.append(
                f"{fid} | {ext} | {res} | v={vcodec} a={acodec} | {note}".strip()
            )
        return lines


def download(
    url: str,
    output_dir: Path,
    quality_label: str = "Best quality",
    on_progress: ProgressCallback | None = None,
) -> DownloadResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _require_ffmpeg()
    quality = QUALITY_PRESETS.get(quality_label, QUALITY_PRESETS["Best quality"])

    def hook(status: dict) -> None:
        if on_progress:
            on_progress(status)

    opts: dict = {
        "format": quality,
        "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
        "merge_output_format": "mp4",
        "ffmpeg_location": ffmpeg,
        "postprocessor_args": {
            "Merger": ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"],
        },
        "progress_hooks": [hook],
        "noplaylist": True,
        "restrictfilenames": False,
        "windowsfilenames": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if not info:
            raise RuntimeError("Could not extract video information")

        title = info.get("title") or "video"
        filepath = _resolve_output_path(ydl, info, output_dir)

        if filepath.name.endswith(".mp4.mp4"):
            fixed = filepath.with_name(filepath.stem)
            filepath.rename(fixed)
            filepath = fixed

        filepath = _ensure_aac_audio(filepath, ffmpeg)

        probe = _probe_media(filepath, ffmpeg)
        if not _has_audio_track(probe):
            raise RuntimeError(
                "Downloaded file has no audio track. "
                "Try again or run: pip install -U yt-dlp imageio-ffmpeg"
            )

        codec = _audio_codec(probe)
        if codec != "aac":
            raise RuntimeError(
                f"Audio codec is {codec or 'unknown'}, expected AAC. Try downloading again."
            )

        return DownloadResult(filepath=filepath, title=title)
