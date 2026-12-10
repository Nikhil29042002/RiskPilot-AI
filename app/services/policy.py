from functools import lru_cache
from io import BytesIO

import numpy as np
from pydantic import BaseModel, Field


MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PAGES = 100
MAX_EXTRACTED_CHARS = 64_000
MAX_EXTRACTED_CHUNKS = 128


class PolicyPDFError(ValueError):
    pass


class Passage(BaseModel):
    document_id: int
    document: str
    page: int
    chunk: int
    text: str


class PolicyQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    use_groq: bool = False


def extract_pdf(data: bytes) -> list[dict]:
    from pypdf import PdfReader

    if len(data) > MAX_PDF_BYTES or not data.startswith(b"%PDF-"):
        raise PolicyPDFError("Upload a PDF no larger than 5 MiB")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
            raise PolicyPDFError("PDF must be unencrypted and contain at most 100 pages")
        chunks = []
        extracted_chars = 0
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            extracted_chars += len(text)
            if extracted_chars > MAX_EXTRACTED_CHARS:
                raise PolicyPDFError("PDF exceeds the extracted text limit")
            words = text.split()
            if len(words) > 10000:
                raise PolicyPDFError("PDF page exceeds the text limit")
            for chunk_number, start in enumerate(range(0, len(words), 160), start=1):
                if len(chunks) >= MAX_EXTRACTED_CHUNKS:
                    raise PolicyPDFError("PDF exceeds the extracted passage limit")
                chunks.append(dict(page=page_number, chunk=chunk_number, text=" ".join(words[start:start + 200])))
                if start + 200 >= len(words):
                    break
    except PolicyPDFError:
        raise
    except Exception as exc:
        raise PolicyPDFError("PDF could not be parsed") from exc
    if not chunks:
        raise PolicyPDFError("PDF contains no extractable text")
    return chunks


@lru_cache(maxsize=1)
def embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        revision="1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        trust_remote_code=False,
    )


def embed(texts: list[str]) -> np.ndarray:
    return np.ascontiguousarray(embedding_model().encode(texts, normalize_embeddings=True), dtype=np.float32)


def retrieve(question: str, passages: list[Passage], vectors: list[list[float]], *, limit: int = 4) -> list[Passage]:
    if not passages:
        return []
    import faiss

    matrix = np.ascontiguousarray(vectors, dtype=np.float32)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    scores, positions = index.search(embed([question]), min(len(passages), limit))
    return [passages[position] for score, position in zip(scores[0], positions[0]) if score >= 0.25]
