from dotenv import load_dotenv
load_dotenv()  # reads GOOGLE_API_KEY from .env

from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI

print("Testing embeddings...")
emb = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
vec = emb.embed_query("hello world")
print(f"  OK - embedding length: {len(vec)}")

print("Testing chat model...")
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)
print("  OK -", llm.invoke("Reply with exactly: working").content)