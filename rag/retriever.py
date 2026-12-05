import argparse

from config import (
    RAG_TOP_K,
    RAG_MIN_SIMILARITY
)

from rag.embeddings import embed_query
from rag.vector_store import search_documents


def retrieve_evidence(
    query,
    top_k=RAG_TOP_K,
    source=None
):
    if not query.strip():
        raise ValueError("Query cannot be empty")

    query_embedding = embed_query(query)

    results = search_documents(
        query_embedding=query_embedding,
        top_k=top_k,
        source=source
    )

    evidence = []

    for result in results:
        if result["similarity"] >= RAG_MIN_SIMILARITY:

            result["citation"] = (
                f'[{result["source"]}, '
                f'p. {result["page"]}]'
            )

            evidence.append(result)

    return {
        "query": query,
        "evidence_found": bool(evidence),
        "evidence_count": len(evidence),
        "evidence": evidence
    }


def format_evidence(result):
    if not result["evidence_found"]:
        return (
            "No sufficiently similar evidence "
            "was retrieved. Human review required."
        )

    formatted = []

    for index, item in enumerate(
        result["evidence"], start=1
    ):
        formatted.append(
            f"Evidence {index}\n"
            f"Source: {item['citation']}\n"
            f"Similarity: {item['similarity']:.4f}\n"
            f"Content: {item['text']}\n"
        )

    return "\n".join(formatted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("query")

    parser.add_argument(
        "--source",
        default=None
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=RAG_TOP_K
    )

    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top-k must be positive")

    result = retrieve_evidence(
        args.query,
        top_k=args.top_k,
        source=args.source
    )

    print("\n" + "=" * 60)
    print("RAG RETRIEVAL RESULTS")
    print("=" * 60)

    print(f"\nQuery: {result['query']}")
    print(
        f"Evidence found: "
        f"{result['evidence_found']}"
    )
    print(
        f"Evidence count: "
        f"{result['evidence_count']}"
    )

    print("\n" + format_evidence(result))