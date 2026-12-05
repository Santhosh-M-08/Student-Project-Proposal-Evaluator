from rag.document_loader import load_documents
from rag.embeddings import embed_documents
from rag.vector_store import store_documents


def ingest_documents():
    print("=" * 60)
    print("DOCUMENT INGESTION PIPELINE")
    print("=" * 60)

    print("\nStep 1: Loading PDF documents")

    documents = load_documents()

    if not documents:
        raise ValueError("No document chunks found")

    print(f"\nTotal chunks: {len(documents)}")

    print("\nStep 2: Generating embeddings")

    texts = [
        document["text"]
        for document in documents
    ]

    embeddings = []

    batch_size = 16

    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]

        embeddings.extend(
            embed_documents(batch)
        )

        print(
            f"Embedded {len(embeddings)}"
            f"/{len(texts)} chunks"
        )

    print("\nStep 3: Storing embeddings in ChromaDB")

    total = store_documents(
        documents,
        embeddings
    )

    print("\n" + "=" * 60)
    print("INGESTION COMPLETED SUCCESSFULLY")
    print(f"Total stored chunks: {total}")
    print(
        f"Embedding dimensions: "
        f"{len(embeddings[0])}"
    )
    print("=" * 60)


if __name__ == "__main__":
    ingest_documents()