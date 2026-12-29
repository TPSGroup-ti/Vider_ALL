"""Cristal update API. Protect all operational endpoints with an owner key."""
from __future__ import annotations

import hmac
import os
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from cristal_update_service import CristalUpdateService

app = FastAPI(
    title="Cristal Hardware & Software Update API",
    version="1.0.0",
    description="Safe host inventory, compatibility checks and plan-only update preparation.",
)
service = CristalUpdateService()


class PrepareRequest(BaseModel):
    target: str = Field(default="ai-compatible-runtime", min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


def require_owner(x_cristal_owner_key: str | None = Header(default=None, alias="X-Cristal-Owner-Key")) -> None:
    expected = os.getenv("CRISTAL_UPDATE_API_KEY")
    if not expected:
        raise HTTPException(status_code=503, detail="Owner authentication is not configured")
    if not x_cristal_owner_key or not hmac.compare_digest(x_cristal_owner_key, expected):
        raise HTTPException(status_code=401, detail="Owner authentication required")


@app.get("/update/health")
def health() -> dict[str, str]:
    return {"service": "cristal-update", "status": "ok", "mode": "plan-only"}


@app.post("/update/check-hardware", dependencies=[Depends(require_owner)])
def check_hardware() -> dict[str, Any]:
    return service.check_hardware()


@app.post("/update/check-software", dependencies=[Depends(require_owner)])
def check_software() -> dict[str, Any]:
    return service.check_software()


@app.post("/update/prepare", dependencies=[Depends(require_owner)])
def prepare_update(request: PrepareRequest) -> dict[str, Any]:
    return service.prepare(request.model_dump())


@app.get("/update/status", dependencies=[Depends(require_owner)])
def update_status() -> dict[str, Any]:
    return service.status()
