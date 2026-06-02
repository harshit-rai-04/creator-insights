"""app.py — FastAPI server: serves the UI, the video metrics, and the streaming chat."""
from fastapi import FastAPI
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
import chat  # loads the vector store + records once at startup

app = FastAPI(title="Creator Insights RAG")

@app.get("/")
def index():
    return FileResponse("index.html")

@app.get("/api/videos")
def videos():
    return chat.RECORDS

class ChatReq(BaseModel):
    question: str
    history: list = []

@app.post("/api/chat")
def ask(req: ChatReq):
    history = [tuple(m) for m in req.history]
    return StreamingResponse(chat.stream_answer(req.question, history),
                             media_type="text/plain; charset=utf-8")