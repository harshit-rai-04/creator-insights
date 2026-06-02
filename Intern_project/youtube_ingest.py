from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound
import yt_dlp

# Inputs CAN be hardcoded (the rules allow it). Outputs cannot.
YOUTUBE_URL = "https://www.youtube.com/watch?v=s7aOJYueEtI&t=13s"

def get_video_id(url):
    if "watch?v=" in url:
        return url.split("watch?v=")[1].split("&")[0]
    if "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0]
    if "shorts/" in url:
        return url.split("shorts/")[1].split("?")[0]
    raise ValueError("Couldn't parse a video id from that URL")

def fetch_transcript(video_id):
    ytt_api = YouTubeTranscriptApi()
    transcript_list = ytt_api.list(video_id)   # all available caption tracks

    # Prefer any English variant (a manual track is chosen over auto-generated).
    try:
        transcript = transcript_list.find_transcript(
            ["en", "en-US", "en-GB", "en-IN"]
        )
    except NoTranscriptFound:
        # No English track exists -> take the first available track
        # (e.g. Hindi) and translate it to English when possible.
        transcript = next(iter(transcript_list))
        if transcript.is_translatable:
            transcript = transcript.translate("en")

    print(f"[transcript] using '{transcript.language_code}' "
          f"(auto-generated={transcript.is_generated})")

    fetched = transcript.fetch()
    segments = [{"text": s.text, "start": s.start, "duration": s.duration}
                for s in fetched]
    full_text = " ".join(s["text"] for s in segments)
    return full_text, segments

def fetch_metadata(url):
    with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return {
        "video_id": info.get("id"),
        "title": info.get("title"),
        "creator": info.get("uploader") or info.get("channel"),
        "follower_count": info.get("channel_follower_count"),
        "views": info.get("view_count"),
        "likes": info.get("like_count"),
        "comments": info.get("comment_count"),
        "duration_sec": info.get("duration"),
        "upload_date": info.get("upload_date"),   # YYYYMMDD
        "hashtags": info.get("tags"),
    }

if __name__ == "__main__":
    vid = get_video_id(YOUTUBE_URL)
    text, segments = fetch_transcript(vid)
    meta = fetch_metadata(YOUTUBE_URL)

    print("=== METADATA ===")
    for k, v in meta.items():
        print(f"{k}: {v}")
    print(f"\n=== TRANSCRIPT ({len(segments)} segments) ===")
    print(text[:500], "...")