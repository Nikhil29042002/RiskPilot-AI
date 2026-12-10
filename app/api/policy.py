from pathlib import PureWindowsPath

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.policy import PolicyDocument
from app.services.policy import MAX_PDF_BYTES, Passage, PolicyPDFError, PolicyQuestion, embed, extract_pdf, retrieve

router = APIRouter(prefix="/api/v1/policy", tags=["Policy"])
MAX_POLICY_DOCUMENTS = 100
MAX_POLICY_PASSAGES = 4096


async def pdf_upload(request: Request):
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "multipart/form-data":
        raise HTTPException(status_code=415, detail="Use multipart/form-data")
    try:
        form = await request.form(max_files=1, max_fields=0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid multipart upload") from exc
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(status_code=422, detail="A single file upload is required")
        file_type = (file.content_type or "").split(";", 1)[0].strip().lower()
        if file_type != "application/pdf" or not (file.filename or "").lower().endswith(".pdf"):
            raise HTTPException(status_code=415, detail="Upload an application/pdf file with a .pdf extension")
        if file.size is not None and file.size > MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail="PDF exceeds 5 MiB")
        yield file
    finally:
        await form.close()


@router.post("/documents", status_code=201, openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}},
    }}}},
})
def upload_document(file: UploadFile = Depends(pdf_upload), db: Session = Depends(get_db)):
    filename = PureWindowsPath(file.filename or "policy.pdf").name[:255] or "policy.pdf"
    try:
        data = file.file.read(MAX_PDF_BYTES + 1)
        if len(data) > MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail="PDF exceeds 5 MiB")
        chunks = extract_pdf(data)
    except PolicyPDFError as exc:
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
    documents = select(PolicyDocument).order_by(PolicyDocument.id).limit(MAX_POLICY_DOCUMENTS + 1)
    for index, document in enumerate(db.scalars(documents), start=1):
        if index > MAX_POLICY_DOCUMENTS or len(passages) + len(document.chunks) > MAX_POLICY_PASSAGES:
            raise HTTPException(status_code=503, detail="Policy corpus exceeds local search limits")
        passages.extend(Passage(document_id=document.id, document=document.filename, **chunk) for chunk in document.chunks)
        vectors.extend(document.vectors)
    return retrieve(question, passages, vectors)


@router.post("/questions")
def answer_policy_question(payload: PolicyQuestion, db: Session = Depends(get_db)):
    try:
        passages = search_policies(payload.question, db)
    except HTTPException:
        raise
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
