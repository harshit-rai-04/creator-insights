# Creator Insights — RAG comparison of two short-form videos

A full-stack RAG app that takes a YouTube video and an Instagram Reel, pulls their
transcripts and live engagement metrics, and lets you chat with both — why one
out-performed the other, comparing the hooks, improvement ideas — with streaming
answers, source citations, and conversation memory.

## What it does
- Takes one YouTube URL + one Instagram Reel URL (hardcoded inputs; everything
  derived from them is computed live, nothing hardcoded).
- Pulls transcript + metadata for both; engagement rate = (likes + comments) / views × 100.
- Chunks + embeds transcripts into ChromaDB, tagged Video A / Video B.
- Chat UI with streaming, citations, and memory.

## Architecture
URLs → ingest (per platform) → normalize → chunk + embed → ChromaDB + records.json → RAG chat → FastAPI + UI

- `youtube_ingest.py` — YouTube transcript (with en-IN / Hindi language fallback) + metadata via yt-dlp
- `instagram_ingest.py` — Reel likes/comments via yt-dlp; **views + follower count via Instagram's public web endpoint**; transcript via yt-dlp download + faster-whisper (Reels have no captions)
- `build_store.py` — orchestrates both, normalizes into one record schema, chunks (timestamp-aware), embeds with Gemini, writes ChromaDB + `data/records.json`
- `chat.py` — RAG: exact numbers from records.json, semantic content from ChromaDB, streams via gemini-2.5-flash, cites sources, keeps memory
- `app.py` + `index.html` — FastAPI server + frontend

## Key decisions
- **ChromaDB** — embedded, zero-infra, right for this scale. At scale I'd move to Qdrant/Pinecone.
- **~900-char chunks on transcript-segment boundaries** — speech is low-density, so this is small enough for precise retrieval but keeps an idea intact; chunking on segment boundaries preserves each chunk's start timestamp, which is what makes "the first 5 seconds" answerable.
- **Numbers vs transcript routed separately** — vector search is bad at exact numbers, so metrics live in JSON and only transcripts go in the vector DB; both numeric and semantic questions then answer reliably.
- **Instagram metadata** — yt-dlp gives likes/comments but not views or follower count, so I pull those from Instagram's public `web_profile_info` endpoint (free, no key). Defensible but rate-limited (see scaling).
- **Models** — `gemini-embedding-001` + `gemini-2.5-flash` (free tier, cheap, fast — right for comparison/synthesis).

## Cost & scaling (≈1,000 creators/day = ~2,000 videos/day)
- **Caching is the main lever**: transcripts + embeddings are written to disk keyed per video, so the same video is never reprocessed.
- **What breaks**: `youtube-transcript-api` gets IP-blocked on cloud hosts (needs residential proxies); Instagram's public endpoint is rate-limited (needs proxies or a paid data API at volume); Whisper transcription is the main per-new-video cost (use hosted Whisper e.g. Groq, or batch on GPU).
- **Cheapest-quality path**: cheap/free embeddings, aggressive caching, a Flash-class LLM for synthesis, async ingestion queue.

## Setup
1. Python 3.12, create a venv, `pip install -r requirements.txt`
2. Create `.env` with `GOOGLE_API_KEY=...` (from aistudio.google.com)
3. Set the two URLs at the top of `build_store.py`
4. `python build_store.py`  (builds the vector store)
5. `python -m uvicorn app:app --port 8000` → open http://localhost:8000

## Limitations
- Single-pair demo; backend loads the store at startup (restart after a rebuild).
- Instagram follower/view lookup needs a public account.
- Frontend is intentionally framework-free for speed; could be React.