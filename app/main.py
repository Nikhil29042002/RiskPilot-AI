from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from app.api.auth import authorize
from app.api.limits import RequestLimits
from app.api.routes import router
from app.api.policy import router as policy_router
from app.api.workflow import router as workflow_router
from app.db.base import Base
from app.db.session import engine
from app.models.analysis import RiskAnalysis  # noqa: F401, registers model
from app.core.config import get_settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().auto_create_tables:
        Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="RiskPilot AI", version="0.2.0", lifespan=lifespan)
app.add_middleware(RequestLimits)
app.include_router(router)
app.include_router(policy_router, dependencies=[Depends(authorize)])
app.include_router(workflow_router, dependencies=[Depends(authorize)])


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, error: SQLAlchemyError):
    logging.getLogger(__name__).error("database_error method=%s type=%s", request.method, type(error).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    details = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": details})
