import os
import yt_dlp
import imageio_ffmpeg
from faster_whisper import WhisperModel
import requests
import re

IG_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "x-ig-app-id": "936619743392459",
    "Accept-Language": "en-US,en;q=0.9",
}

def get_web_stats(username, shortcode):
    """Followers + reel view count from Instagram's public web endpoint."""
    out = {"follower_count": None, "view_count": None}
    try:
        url = "https://www.instagram.com/api/v1/users/web_profile_info/"
        r = requests.get(url, params={"username": username}, headers=IG_HEADERS, timeout=20)
        r.raise_for_status()
        user = r.json()["data"]["user"]
        out["follower_count"] = user.get("edge_followed_by", {}).get("count")
        for e in user.get("edge_owner_to_timeline_media", {}).get("edges", []):
            if e["node"].get("shortcode") == shortcode:
                out["view_count"] = (e["node"].get("video_view_count")
                                     or e["node"].get("video_play_count"))
                break
    except Exception as ex:
        print(f"[web stats] could not fetch followers/views: {ex!r}")
    return out

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# Hardcoded input is allowed. Use a REAL public Reel URL.
INSTAGRAM_URL = "https://www.instagram.com/p/DXolWNbDFwg/"

DOWNLOAD_DIR = "downloads"


def fetch_metadata(url):
    """Whatever yt-dlp can get for free (likes, comments, duration, creator...)."""
    opts = {"skip_download": True, "ffmpeg_location": FFMPEG, "quiet": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def download_video(url):
    """Download the Reel as a single mp4 we can transcribe."""
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    opts = {
        "format": "mp4/best",        # one combined file -> no ffmpeg merge needed
        "outtmpl": os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s"),
        "ffmpeg_location": FFMPEG,
        "quiet": True,
        "overwrites": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)


def transcribe(media_path):
    """Transcribe the Reel's audio locally with Whisper (CPU)."""
    # 'base' = good speed/accuracy on CPU. First run downloads the model (~140 MB).
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, info = model.transcribe(media_path)
    parts = [{"text": s.text.strip(), "start": s.start, "duration": s.end - s.start}
             for s in segments]
    full_text = " ".join(p["text"] for p in parts)
    return full_text, parts, info.language

if __name__ == "__main__":
    print("1/3 Fetching metadata...")
    meta = fetch_metadata(INSTAGRAM_URL)

    username = meta.get("uploader_id") or meta.get("channel") or "mrwhosetheboss"
    # uploader_id is numeric; the handle is in webpage_url like /mrwhosetheboss/...
    handle_match = re.search(r"instagram\.com/([^/]+)/", meta.get("uploader_url", "") or "")
    username = handle_match.group(1) if handle_match else "mrwhosetheboss"

    web = get_web_stats(username, meta.get("id"))

    likes = meta.get("like_count") or 0
    comments = meta.get("comment_count") or 0
    views = web["view_count"]
    eng_rate = round((likes + comments) / views * 100, 2) if views else None
    hashtags = re.findall(r"#(\w+)", meta.get("description") or "")

    record = {
        "platform": "instagram",
        "video_id": meta.get("id"),
        "creator": meta.get("uploader"),
        "follower_count": web["follower_count"],
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagement_rate": eng_rate,
        "duration_sec": meta.get("duration"),
        "upload_date": meta.get("upload_date"),
        "hashtags": hashtags,
        "caption": meta.get("description"),
    }

    print("\n=== INSTAGRAM RECORD ===")
    for k, v in record.items():
        print(f"{k}: {v}")

    print("\n2/3 Downloading the Reel...")
    path = download_video(INSTAGRAM_URL)
    print(f"    saved: {path}")

    print("3/3 Transcribing...")
    text, parts, lang = transcribe(path)
    print(f"\n=== TRANSCRIPT (lang={lang}, {len(parts)} segments) ===")
    print(text[:400], "...")