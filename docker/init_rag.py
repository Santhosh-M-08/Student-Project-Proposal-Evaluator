"""Populate the Compose deployment's policy index on its first start."""

from rag.ingest import ingest_documents
from rag.vector_store import get_collection


def main():
    collection = get_collection()
    count = collection.count()
    if count:
        print(f"Policy index already contains {count} chunks; skipping ingestion.")
        return
    ingest_documents()


if __name__ == "__main__":
    main()
