import os

import chromadb

from config import (
    CHROMA_PATH,
    CHROMA_COLLECTION,
    EMBEDDING_MODEL
)


def get_client():
    host = os.getenv("CHROMA_SERVER_HOST")
    if host:
        return chromadb.HttpClient(
            host=host,
            port=int(os.getenv("CHROMA_SERVER_PORT", "8000")),
        )

    return chromadb.PersistentClient(
        path=str(CHROMA_PATH)
    )


def get_collection():
    client = get_client()

    collection = client.get_or_create_collection(
        name=CHROMA_COLLECTION,
        embedding_function=None,
        configuration={
            "hnsw": {
                "space": "cosine"
            }
        },
        metadata={
            "embedding_model": EMBEDDING_MODEL
        }
    )

    stored_model = collection.metadata.get(
        "embedding_model"
    )

    if stored_model != EMBEDDING_MODEL:
        raise RuntimeError(
            "Embedding model has changed. "
            "Rebuild the knowledge base."
        )

    return collection


def store_documents(documents, embeddings):
    if not documents:
        raise ValueError("No documents to store")

    if len(documents) != len(embeddings):
        raise ValueError(
            "Document and embedding count mismatch"
        )

    collection = get_collection()

    ids = []
    texts = []
    metadatas = []

    for document in documents:
        ids.append(document["id"])
        texts.append(document["text"])

        metadatas.append({
            "source": document["source"],
            "page": document["page"],
            "chunk": document["chunk"]
        })

    collection.upsert(
        ids=ids,
        documents=texts,
        embeddings=embeddings,
        metadatas=metadatas
    )

    # Remove chunks from deleted or modified documents.
    existing_ids = set(collection.get()["ids"])
    stale_ids = existing_ids - set(ids)

    if stale_ids:
        collection.delete(ids=list(stale_ids))

    return collection.count()


def search_documents(
    query_embedding,
    top_k=5,
    source=None
):
    collection = get_collection()

    count = collection.count()

    if count == 0:
        return []

    arguments = {
        "query_embeddings": [query_embedding],
        "n_results": min(top_k, count),
        "include": [
            "documents",
            "metadatas",
            "distances"
        ]
    }

    if source:
        arguments["where"] = {
            "source": source
        }

    results = collection.query(**arguments)

    passages = []

    for index, text in enumerate(
        results["documents"][0]
    ):
        metadata = results["metadatas"][0][index]
        distance = results["distances"][0][index]

        similarity = 1 - distance

        passages.append({
            "text": text,
            "source": metadata["source"],
            "page": metadata["page"],
            "chunk": metadata["chunk"],
            "similarity": round(similarity, 4)
        })

    return passages