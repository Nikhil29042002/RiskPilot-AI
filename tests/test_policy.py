from io import BytesIO

import numpy as np
from fastapi.testclient import TestClient
from reportlab.pdfgen.canvas import Canvas

from app.api import policy as api
from app.main import app
from app.services import policy


def test_pdf_upload_and_citations(monkeypatch):
    def encode(texts):
        return np.asarray([[1, 0] if "drawdown" in text.lower() else [0, 1] for text in texts], dtype=np.float32)

    monkeypatch.setattr(api, "embed", encode)
    monkeypatch.setattr(policy, "embed", encode)
    data = BytesIO()
    document = Canvas(data)
    document.drawString(72, 720, "Single issuer limit is 25 percent.")
    document.showPage()
    document.drawString(72, 720, "The drawdown escalation threshold is 10 percent.")
    document.save()

    with TestClient(app) as client:
        invalid = client.post("/api/v1/policy/documents", files={"file": ("invalid.pdf", b"bad")})
        assert invalid.status_code == 422
        upload = client.post("/api/v1/policy/documents", files={"file": ("policy.pdf", data.getvalue())})
        assert upload.status_code == 201, upload.text
        result = client.post("/api/v1/policy/questions", json={"question": "What is the drawdown threshold?"})
        assert result.status_code == 200
        answer = result.json()
        assert "10 percent" in answer["answer"]
        assert answer["sources"] == [{
            "document_id": upload.json()["id"], "document": "policy.pdf", "page": 2,
            "chunk": 1, "text": answer["answer"],
        }]


def test_upload_limits_and_media_type(monkeypatch):
    def unexpected_embedding(texts):
        raise AssertionError("Rejected uploads must not reach the embedding model")

    monkeypatch.setattr(api, "embed", unexpected_embedding)
    path = "/api/v1/policy/documents"
    pdf = b"%PDF-1.4\ninvalid"
    with TestClient(app) as client:
        assert client.post(path, json={}).status_code == 415
        assert client.post(path, files={"file": ("policy.pdf", pdf, "text/plain")}).status_code == 415
        assert client.post(path, files={"file": ("policy.txt", pdf, "application/pdf")}).status_code == 415
        assert client.post(path, files={"file": ("policy.pdf", pdf, "application/pdf")}).status_code == 422
        assert client.post(path, files=[
            ("file", ("first.pdf", pdf, "application/pdf")),
            ("file", ("second.pdf", pdf, "application/pdf")),
        ]).status_code == 400
        oversized = pdf.ljust(policy.MAX_PDF_BYTES + 1, b" ")
        assert client.post(path, files={"file": ("policy.pdf", oversized)}).status_code == 413
