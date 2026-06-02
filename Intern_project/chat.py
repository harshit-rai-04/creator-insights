"""
chat.py — RAG chat over the two videos. Routes EXACT numbers from records.json and
SEMANTIC content from ChromaDB, streams the answer, cites sources, remembers the convo.
Run directly for a terminal chat; the API will import it later.
"""
import json
from dotenv import load_dotenv
load_dotenv()

from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_chroma import Chroma

CHROMA_DIR, RECORDS_PATH, COLLECTION = "chroma_db", "data/records.json", "videos"
EMBED_MODEL, CHAT_MODEL = "models/gemini-embedding-001", "gemini-2.5-flash"

# Loaded ONCE from disk — no re-ingest, no re-embed (that's the scalability win).
_emb = GoogleGenerativeAIEmbeddings(model=EMBED_MODEL)
_db = Chroma(persist_directory=CHROMA_DIR, collection_name=COLLECTION, embedding_function=_emb)
_llm = ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0.2)
with open(RECORDS_PATH, encoding="utf-8") as f:
    RECORDS = json.load(f)

SYSTEM = (
    "You are an analytics assistant for a creator comparing two short-form videos, "
    "Video A (YouTube) and Video B (Instagram). Answer using BOTH the METRICS (exact numbers: "
    "views, followers, engagement) and the TRANSCRIPT EXCERPTS (what was said). When you use a "
    "transcript excerpt, cite it inline like [Video A @ 12s]. Use metrics verbatim for numeric "
    "questions. If the data lacks something, say so. Be concise and specific."
)

def _metrics_block():
    rows = []
    for label, r in RECORDS.items():
        rows.append(
            f"Video {label} [{r['platform']}] creator={r['creator']} followers={r['follower_count']} "
            f"views={r['views']} likes={r['likes']} comments={r['comments']} "
            f"engagement_rate={r['engagement_rate']}% duration={r['duration_sec']}s "
            f"uploaded={r['upload_date']} hashtags={r['hashtags']} caption={r['title_or_caption']!r}"
        )
    return "\n".join(rows)

def _opening(label):
    """Fetch a video's first chunk (its hook), regardless of similarity score."""
    res = _db.get(where={"$and": [{"label": label}, {"chunk_index": 0}]})
    docs, metas = res.get("documents") or [], res.get("metadatas") or []
    return (docs[0], metas[0]) if docs else (None, None)

def retrieve(question, k=8):
    excerpts, sources, seen = [], [], set()
    # Always include each video's opening so "first 5 seconds / hook" questions work.
    for label in ("A", "B"):
        doc, meta = _opening(label)
        if doc:
            tag = f"Video {label} @ {int(meta.get('start') or 0)}s"
            excerpts.append(f"[{tag}] {doc}")
            sources.append(tag)
            seen.add((label, 0))
    # Then add the top semantic matches.
    for h in _db.similarity_search(question, k=k):
        key = (h.metadata["label"], h.metadata.get("chunk_index"))
        if key in seen:
            continue
        tag = f"Video {h.metadata['label']} @ {int(h.metadata['start'])}s"
        excerpts.append(f"[{tag}] {h.page_content}")
        sources.append(tag)
        seen.add(key)
    return "\n\n".join(excerpts), list(dict.fromkeys(sources))

def stream_answer(question, history):
    excerpts, sources = retrieve(question)
    system = SYSTEM + "\n\nMETRICS:\n" + _metrics_block() + "\n\nTRANSCRIPT EXCERPTS:\n" + excerpts
    messages = [("system", system)] + history + [("human", question)]
    for chunk in _llm.stream(messages):
        if chunk.content:
            yield chunk.content
    yield f"\n\n— sources: {', '.join(sources)}"

if __name__ == "__main__":
    print("RAG chat ready. Ask away (type 'quit' to exit).\n")
    history = []
    while True:
        try:
            q = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in ("quit", "exit", ""):
            break
        print("Bot: ", end="", flush=True)
        full = ""
        for piece in stream_answer(q, history):
            print(piece, end="", flush=True)
            full += piece
        print("\n")
        history += [("human", q), ("ai", full.split("\n\n— sources:")[0])]