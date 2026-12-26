import re
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

POST_PATH = re.compile(r"^/[A-Za-z0-9_]+/status/\d+/?$")


def validate_x_url(url: str) -> str:
    parsed = urlparse(url.strip())
    allowed_hosts = {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}
    if parsed.scheme not in {"https", "http"} or parsed.hostname not in allowed_hosts:
        raise ValueError(
            "Please send a normal x.com or twitter.com post link."
        )
    if not POST_PATH.fullmatch(parsed.path):
        raise ValueError(
            "That doesn’t look like a supported X post URL. Send a link like "
            "https://x.com/username/status/123456789"
        )
    return url.strip()


def download_x_video(url: str, output_dir: str) -> tuple[str, str]:
    checked_url = validate_x_url(url)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    options = {
        "format": "best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "outtmpl": str(output / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
        "retries": 2,
        "max_filesize": 49 * 1024 * 1024,
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(checked_url, download=True)
            title = info.get("title") or "X video"
            prepared = Path(ydl.prepare_filename(info))
            candidates = [prepared]
            if prepared.suffix.lower() != ".mp4":
                candidates.insert(0, prepared.with_suffix(".mp4"))
            candidates.extend(
                p for p in output.iterdir()
                if p.is_file() and p not in candidates
            )
            for candidate in candidates:
                if candidate.is_file() and candidate.stat().st_size > 0:
                    return str(candidate), title
    except yt_dlp.utils.DownloadError as exc:
        raise RuntimeError("The post could not be downloaded.") from exc

    raise RuntimeError("No downloadable video was found in that post.")
