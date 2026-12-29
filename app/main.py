"""HTTP API for the AI security evidence pack. Swagger UI at /docs, OpenAPI at /openapi.json.

The caller's role comes from the X-Role header set by the gateway, never from the body.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import mcp_server
from app.agent import EvidenceAgent
from app.aws import AwsEvidenceSource
from app.config import Settings, get_settings
from app.llm import build_summary_model
from app.seed import StubEvidenceSource, seed
from app.store import Store, build_store
from app.tools import authorize, list_controls, verify_pack

app = FastAPI(
    title="AI Security Governance Evidence Pack (ch35)",
    version="0.1.0",
    description="Collects read-only evidence for AI security controls, maps it to controls, writes a summary "
                "with gaps called out, and stores a hashed pack. PRD: PRD-CH35-AI-SECURITY-EVIDENCE-PACK.",
)


class ErrorOut(BaseModel):
    code: str
    message: str


class ControlOut(BaseModel):
    id: str
    title: str
    config_rule: str
    event_name: str


class EvidenceOut(BaseModel):
    source: str
    ref: str


class RowOut(BaseModel):
    control_id: str
    title: str
    status: str = Field(description="evidenced or gap")
    gap: str | None
    evidence: list[EvidenceOut]


class PackOut(BaseModel):
    id: str
    generated_at: str
    requested_by: str
    summary: str
    rows: list[RowOut]
    sha256: str


class PackRequest(BaseModel):
    requested_by: str = Field(min_length=1, max_length=60, examples=["analyst-01"])


class GenerateOut(BaseModel):
    pack: PackOut
    trace: list[str] = Field(description="Ordered steps the agent took (no personal data).")


class VerifyOut(BaseModel):
    pack_id: str
    valid: bool
    sha256: str


_state: dict[str, Any] = {}


def get_store() -> Store:
    return _state["store"]


def get_agent() -> EvidenceAgent:
    return _state["agent"]


def get_role(request: Request) -> str:
    role = request.headers.get("X-Role")
    if not role:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "X-Role header is required"})
    return role


def require(action: str):
    def check(role: str = Depends(get_role)) -> str:
        try:
            authorize(role, action)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail={"code": "forbidden", "message": str(exc)}) from exc
        return role
    return check


@app.on_event("startup")
def startup() -> None:
    settings: Settings = get_settings()
    store = build_store(settings.database_url)
    seed(store)
    source = AwsEvidenceSource(settings) if settings.evidence_source == "aws" else StubEvidenceSource()
    _state["store"] = store
    _state["agent"] = EvidenceAgent(store, source, build_summary_model(settings))
    mcp_server.bind(store, _state["agent"])


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=detail)


@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe")
def ready() -> dict[str, Any]:
    s = get_settings()
    return {"status": "ok", "model": s.model_provider, "evidence_source": s.evidence_source,
            "store": "postgres" if s.database_url else "memory"}


@app.get("/v1/controls", response_model=list[ControlOut], tags=["controls"], summary="List the control catalogue",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def controls(role: str = Depends(require("read")), store: Store = Depends(get_store)) -> list[ControlOut]:
    return [ControlOut(**c) for c in list_controls(store)]


@app.post("/v1/packs", response_model=GenerateOut, status_code=201, tags=["packs"],
          summary="Generate an evidence pack (read-only collection, stored with a SHA-256 hash)",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def generate(body: PackRequest, role: str = Depends(require("generate"))) -> GenerateOut:
    result = get_agent().generate(body.requested_by)
    return GenerateOut(pack=PackOut(**result.pack), trace=result.trace)


@app.get("/v1/packs", response_model=list[PackOut], tags=["packs"], summary="List stored evidence packs",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def list_packs(role: str = Depends(require("read")), store: Store = Depends(get_store)) -> list[PackOut]:
    return [PackOut(**p) for p in store.list("pack")]


@app.get("/v1/packs/{pack_id}/verify", response_model=VerifyOut, tags=["packs"],
         summary="Recompute a stored pack's hash and report whether it still matches",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def verify(pack_id: str, role: str = Depends(require("read")), store: Store = Depends(get_store)) -> VerifyOut:
    result = verify_pack(store, pack_id)
    if result is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "pack not found"})
    return VerifyOut(**result)
