from secrets import compare_digest
import json
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.policy import search_policies
from app.api.routes import run_analysis
from app.core.config import get_settings
from app.db.session import get_db
from app.models.workflow import AuditEvent, WorkflowRun
from app.schemas.risk import RiskRequest
from app.services.reports import render_report
from app.services.workflow import build_workflow, run_workflow

router = APIRouter(prefix="/api/v1/workflows", tags=["Workflows"])
logger = logging.getLogger("uvicorn.error.riskpilot")


class WorkflowRequest(RiskRequest):
    question: str = Field(default="", max_length=1000)


@router.post("/risk")
def analyze_workflow(request: WorkflowRequest, db: Session = Depends(get_db)):
    graph = build_workflow(run_analysis, lambda question: search_policies(question, db))
    try:
        result = run_workflow(graph, request, request.question.strip())
        db.add(WorkflowRun(id=result["run_id"], details=result))
        db.add(AuditEvent(run_id=result["run_id"], action="workflow_completed"))
        db.commit()
        logger.info("%s", json.dumps({
            "event": "workflow_completed", "run_id": result["run_id"], "timings_ms": result["timings_ms"],
        }))
        return {"approval_status": "pending", **result}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error("workflow_failed type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Workflow unavailable") from exc


@router.post("/{run_id}/approve")
def approve_report(run_id: str, db: Session = Depends(get_db), x_approval_key: str = Header(default="")):
    key = get_settings().approval_key.get_secret_value()
    if not key or not compare_digest(x_approval_key.encode(), key.encode()):
        raise HTTPException(status_code=403, detail="Approval credentials required")
    record = find_run(run_id, db)
    if not record.approved:
        pdf = render_report(record.details)
        updated = db.execute(
            update(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.approved.is_(False))
            .values(approved=True, report_pdf=pdf)
        )
        if updated.rowcount:
            db.add(AuditEvent(run_id=run_id, action="report_approved"))
        db.commit()
    return {"run_id": run_id, "approval_status": "approved"}


def find_run(run_id: str, db: Session) -> WorkflowRun:
    record = db.get(WorkflowRun, run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return record


@router.get("/{run_id}")
def get_workflow(run_id: str, db: Session = Depends(get_db)):
    record = find_run(run_id, db)
    return {"approval_status": "approved" if record.approved else "pending", **record.details}


@router.get("/{run_id}/report")
def download_report(run_id: str, db: Session = Depends(get_db)):
    record = find_run(run_id, db)
    if not record.approved or record.report_pdf is None:
        raise HTTPException(status_code=409, detail="Report approval required")
    return Response(
        record.report_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="riskpilot-assessment.pdf"'},
    )


@router.get("/{run_id}/alerts")
def list_alerts(run_id: str, db: Session = Depends(get_db)):
    return find_run(run_id, db).details["alerts"]


@router.get("/{run_id}/audit")
def audit_history(run_id: str, db: Session = Depends(get_db)):
    find_run(run_id, db)
    records = db.scalars(select(AuditEvent).where(AuditEvent.run_id == run_id).order_by(AuditEvent.id))
    return [{"action": record.action, "created_at": record.created_at} for record in records]
