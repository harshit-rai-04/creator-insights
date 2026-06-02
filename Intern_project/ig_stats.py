import requests

USERNAME = "mrwhosetheboss"
REEL_SHORTCODE = "DXolWNbDFwg"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "x-ig-app-id": "936619743392459",          # Instagram's public web app id
    "Accept-Language": "en-US,en;q=0.9",
}

def get_profile(username):
    url = "https://www.instagram.com/api/v1/users/web_profile_info/"
    r = requests.get(url, params={"username": username}, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return r.json()["data"]["user"]

if __name__ == "__main__":
    try:
        user = get_profile(USERNAME)
    except Exception as e:
        print("PROFILE FETCH FAILED (Instagram likely blocked it):", repr(e))
        raise SystemExit(0)

    print("=== FOLLOWERS ===")
    print("followers:", user.get("edge_followed_by", {}).get("count"))
    print("full_name:", user.get("full_name"))

    print("\n=== REEL VIEWS (searching recent posts) ===")
    media = user.get("edge_owner_to_timeline_media", {}).get("edges", [])
    hit = next((e["node"] for e in media
                if e["node"].get("shortcode") == REEL_SHORTCODE), None)
    if hit:
        print("video_view_count:", hit.get("video_view_count"))
        print("video_play_count:", hit.get("video_play_count"))
    else:
        print(f"Reel not in the recent {len(media)} posts — views need another source.")