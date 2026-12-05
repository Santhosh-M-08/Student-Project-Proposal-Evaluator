import httpx

from config import (
    OLLAMA_BASE_URL,
    EMBEDDING_MODEL
)


def generate_embeddings(texts, is_query=False):
    if isinstance(texts, str):
        texts = [texts]

    if not texts:
        return []

    prefix = (
        "search_query: "
        if is_query
        else "search_document: "
    )

    inputs = [
        prefix + text for text in texts
    ]

    try:
        response = httpx.post(
            f"{OLLAMA_BASE_URL}/api/embed",
            json={
                "model": EMBEDDING_MODEL,
                "input": inputs
            },
            timeout=120.0
        )

        response.raise_for_status()

        embeddings = response.json()["embeddings"]

        if len(embeddings) != len(texts):
            raise ValueError(
                "Unexpected number of embeddings"
            )

        return embeddings

    except httpx.HTTPError as error:
        raise RuntimeError(
            "Ollama embedding request failed. "
            "Check whether Ollama is running "
            "and the model is installed."
        ) from error


def embed_documents(texts):
    return generate_embeddings(
        texts,
        is_query=False
    )


def embed_query(query):
    return generate_embeddings(
        [query],
        is_query=True
    )[0]


if __name__ == "__main__":
    query = "What is the maximum project budget?"

    embedding = embed_query(query)

    print("Query:", query)
    print("Embedding dimensions:", len(embedding))
    print("First 10 values:", embedding[:10])