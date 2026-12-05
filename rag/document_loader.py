from pathlib import Path
from pypdf import PdfReader

from config import (
    DOCUMENTS_DIR,
    CHUNK_SIZE,
    CHUNK_OVERLAP
)


def split_text(
    text,
    chunk_size=CHUNK_SIZE,
    overlap=CHUNK_OVERLAP
):
    if not 0 <= overlap < chunk_size:
        raise ValueError("Invalid chunk overlap")

    words = text.split()
    chunks = []

    start = 0

    while start < len(words):
        end = min(start + chunk_size, len(words))

        chunk = " ".join(words[start:end])

        if chunk.strip():
            chunks.append(chunk)

        if end == len(words):
            break

        start = end - overlap

    return chunks


def load_pdf(file_path):
    file_path = Path(file_path)

    reader = PdfReader(file_path)

    documents = []

    for page_number, page in enumerate(
        reader.pages, start=1
    ):
        text = page.extract_text() or ""

        if not text.strip():
            continue

        chunks = split_text(text)

        for index, chunk in enumerate(chunks):
            documents.append({
                "id": (
                    f"{file_path.stem}"
                    f"_p{page_number}_c{index + 1}"
                ),
                "text": chunk,
                "source": file_path.name,
                "page": page_number,
                "chunk": index + 1
            })

    return documents


def load_documents(directory=DOCUMENTS_DIR):
    directory = Path(directory)

    documents = []

    pdf_files = sorted(directory.glob("*.pdf"))

    if not pdf_files:
        raise FileNotFoundError(
            f"No PDFs found in {directory}"
        )

    for pdf_file in pdf_files:
        chunks = load_pdf(pdf_file)

        if not chunks:
            raise ValueError(
                f"No readable text in {pdf_file.name}"
            )

        documents.extend(chunks)

        print(
            f"Loaded {pdf_file.name}: "
            f"{len(chunks)} chunks"
        )

    return documents


if __name__ == "__main__":
    documents = load_documents()

    print("\nTotal chunks:", len(documents))

    if documents:
        print("\nSample chunk:")
        print(documents[0])