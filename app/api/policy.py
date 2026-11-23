from pathlib import PureWindowsPath

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.policy import PolicyDocument
from app.services.policy import MAX_PDF_BYTES, Passage, PolicyQuestion, embed, extract_pdf, retrieve

router = APIRouter(prefix="/api/v1/policy", tags=["Policy"])


@router.post("/documents", status_code=201)
def upload_document(file: UploadFile, db: Session = Depends(get_db)):
    filename = PureWindowsPath(file.filename or "policy.pdf").name[:255] or "policy.pdf"
    try:
        chunks = extract_pdf(file.file.read(MAX_PDF_BYTES + 1))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        vectors = embed([chunk["text"] for chunk in chunks]).tolist()
        document = PolicyDocument(filename=filename, chunks=chunks, vectors=vectors)
        db.add(document)
        db.flush()
        result = {"id": document.id, "document": filename, "chunks": len(chunks)}
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Policy ingestion unavailable") from exc
    return result


def search_policies(question: str, db: Session) -> list[Passage]:
    passages = []
    vectors = []
    for document in db.scalars(select(PolicyDocument).order_by(PolicyDocument.id)):
        passages.extend(Passage(document_id=document.id, document=document.filename, **chunk) for chunk in document.chunks)
        vectors.extend(document.vectors)
    return retrieve(question, passages, vectors)


@router.post("/questions")
def answer_policy_question(payload: PolicyQuestion, db: Session = Depends(get_db)):
    try:
        passages = search_policies(payload.question, db)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Policy retrieval unavailable") from exc
    if passages and payload.use_groq:
        from app.services.llm import select_policy_quote

        try:
            answer, sources = select_policy_quote(payload.question, passages)
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Groq policy assistant unavailable") from exc
        return {"answer": answer, "sources": sources}
    return {
        "answer": passages[0].text if passages else "No supporting passage found.",
        "sources": passages,
    }
