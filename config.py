import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

DOCUMENTS_DIR = BASE_DIR / "documents"
SAMPLE_PROPOSALS_DIR = BASE_DIR / "sample_proposals"

OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL", "http://localhost:11434"
).rstrip("/")

EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "nomic-embed-text"
)

CHROMA_PATH = BASE_DIR / os.getenv(
    "CHROMA_PATH", "chroma_db"
)

CHROMA_COLLECTION = os.getenv(
    "CHROMA_COLLECTION", "department_policies"
)

RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))

RAG_MIN_SIMILARITY = float(
    os.getenv("RAG_MIN_SIMILARITY", "0.40")
)

CHUNK_SIZE = 150
CHUNK_OVERLAP = 30

# A2A specialist configuration

A2A_SERVER_HOST = os.getenv(
    "A2A_SERVER_HOST", "127.0.0.1"
)

A2A_SERVER_PORT = int(
    os.getenv("A2A_SERVER_PORT", "8001")
)

A2A_SERVER_URL = os.getenv(
    "A2A_SERVER_URL",
    "http://127.0.0.1:8001"
).rstrip("/")

A2A_TIMEOUT = float(
    os.getenv("A2A_TIMEOUT", "600")
)