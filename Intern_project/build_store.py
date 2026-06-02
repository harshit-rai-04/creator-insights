"""
build_store.py — ingest both videos, normalize, chunk transcripts (timestamp-aware),
embed with Gemini, and persist to ChromaDB tagged A/B. Run ONCE; it caches to disk.
"""
import os, re, json, shutil
from dotenv import load_dotenv
load_dotenv()

from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma

import youtube_ingest as yt
import instagram_ingest as ig

# Hardcoded INPUTS are allowed (only outputs must be dynamic).
YOUTUBE_URL   = "https://www.youtube.com/watch?v=s7aOJYueEtI"   # Video A
INSTAGRAM_URL = "https://www.instagram.com/p/DXolWNbDFwg/"      # Video B

CHROMA_DIR, RECORDS_PATH, COLLECTION = "chroma_db", "data/records.json", "videos"
EMBED_MODEL = "models/gemini-embedding-001"
CHUNK_CHARS = 900   # ~150 words of speech: precise enough to retrieve, whole enough to keep an idea


def eng_rate(likes, comments, views):
    likes, comments = likes or 0, comments or 0
    return round((likes + comments) / views * 100, 2) if views else None


def build_youtube(url):
    text, segments = yt.fetch_transcript(yt.get_video_id(url))
    m = yt.fetch_metadata(url)
    return {"label": "A", "platform": "youtube", "url": url,
            "video_id": m.get("video_id"), "creator": m.get("creator"),
            "follower_count": m.get("follower_count"), "views": m.get("views"),
            "likes": m.get("likes"), "comments": m.get("comments"),
            "engagement_rate": eng_rate(m.get("likes"), m.get("comments"), m.get("views")),
            "duration_sec": m.get("duration_sec"), "upload_date": m.get("upload_date"),
            "hashtags": m.get("hashtags") or [], "title_or_caption": m.get("title"),
            "transcript": text, "segments": segments}


def ig_handle(meta):
    m = re.search(r"by\s+([A-Za-z0-9_.]+)", meta.get("title", "") or "")
    return m.group(1) if m else None


def build_instagram(url):
    m = ig.fetch_metadata(url)
    handle = ig_handle(m)
    web = ig.get_web_stats(handle, m.get("id")) if handle else {"follower_count": None, "view_count": None}
    text, parts, lang = ig.transcribe(ig.download_video(url))
    views = web.get("view_count")
    return {"label": "B", "platform": "instagram", "url": url,
            "video_id": m.get("id"), "creator": m.get("uploader"),
            "follower_count": web.get("follower_count"), "views": views,
            "likes": m.get("like_count"), "comments": m.get("comment_count"),
            "engagement_rate": eng_rate(m.get("like_count"), m.get("comment_count"), views),
            "duration_sec": m.get("duration"), "upload_date": m.get("upload_date"),
            "hashtags": re.findall(r"#(\w+)", m.get("description") or ""),
            "title_or_caption": m.get("description"), "transcript": text,
            "segments": [{"text": p["text"], "start": p["start"], "duration": p["duration"]} for p in parts]}


def chunk_segments(segments, max_chars=CHUNK_CHARS):
    chunks, cur, start = [], "", None
    for s in segments:
        if start is None:
            start = s["start"]
        cur = (cur + " " + s["text"]).strip() if cur else s["text"].strip()
        if len(cur) >= max_chars:
            chunks.append({"text": cur, "start": start}); cur, start = "", None
    if cur:
        chunks.append({"text": cur, "start": start or 0.0})
    return chunks


def to_documents(rec):
    return [Document(page_content=ch["text"],
                     metadata={"label": rec["label"], "platform": rec["platform"],
                               "video_id": rec["video_id"] or "", "creator": rec["creator"] or "",
                               "start": float(ch["start"] or 0.0), "chunk_index": i})
            for i, ch in enumerate(chunk_segments(rec["segments"]))]


if __name__ == "__main__":
    print("Ingesting Video A (YouTube)...")
    a = build_youtube(YOUTUBE_URL)
    print(f"  {a['creator']} | views={a['views']} eng={a['engagement_rate']}% | {len(a['segments'])} segs")

    print("Ingesting Video B (Instagram)... downloads + Whisper, ~1 min")
    b = build_instagram(INSTAGRAM_URL)
    print(f"  {b['creator']} | views={b['views']} eng={b['engagement_rate']}% | {len(b['segments'])} segs")

    os.makedirs("data", exist_ok=True)
    meta_only = {r["label"]: {k: v for k, v in r.items() if k not in ("segments", "transcript")}
                 for r in (a, b)}
    with open(RECORDS_PATH, "w", encoding="utf-8") as f:
        json.dump(meta_only, f, indent=2, ensure_ascii=False)
    print(f"Saved numbers -> {RECORDS_PATH}")

    docs = to_documents(a) + to_documents(b)
    print(f"Embedding {len(docs)} chunks with Gemini and storing in ChromaDB...")
    shutil.rmtree(CHROMA_DIR, ignore_errors=True)
    emb = GoogleGenerativeAIEmbeddings(model=EMBED_MODEL)
    vectordb = Chroma.from_documents(docs, embedding=emb,
                                     persist_directory=CHROMA_DIR, collection_name=COLLECTION)

    print("\nRetrieval sanity check ('what is this about'):")
    for h in vectordb.similarity_search("what is this video about", k=3):
        print(f"  [{h.metadata['label']} @ {h.metadata['start']:.0f}s] {h.page_content[:70]}...")
    print("\nDone — chroma_db/ and data/records.json are ready.")