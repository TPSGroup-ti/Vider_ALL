from __future__ import annotations
import os
from typing import Any
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from computer_ai.database import Database
from computer_ai.providers import ProviderNotConfigured
from computer_ai.services import AccessDenied, ComputerAIService

DB_PATH = os.getenv("COMPUTER_AI_DB_PATH","data/computer_ai.sqlite3")
service = ComputerAIService(Database(DB_PATH))
app = FastAPI(title="Vela Computer AI",version="0.1.0",description="Provider-backed personal desktop control API")

class RegisterRequest(BaseModel):
    username: str = Field(min_length=2,max_length=80)
    email: str = Field(min_length=5,max_length=254)
    password: str = Field(min_length=10,max_length=256)
class VMCreateRequest(BaseModel):
    name: str = Field(default="My Vela Desktop",min_length=1,max_length=120)
class DesktopCommand(BaseModel):
    action: str = Field(min_length=1,max_length=30)
    params: dict[str,Any] = Field(default_factory=dict)

def current_user(x_api_key: str | None = Header(default=None,alias="X-API-Key")):
    user = service.authenticate(x_api_key or "")
    if not user: raise HTTPException(status_code=401,detail="Invalid or missing API key")
    return user

@app.get("/")
def health():
    return {"service":"Vela Computer AI","version":"0.1.0","status":"online",
            "vm_provider_configured":service.vm_provider is not None,
            "desktop_executor_configured":service.desktop_executor is not None,
            "cloud_provider_configured":service.cloud_provider is not None}

@app.post("/auth/register",status_code=201)
def register(body: RegisterRequest):
    try: return {"ok":True,**service.register_user(body.username,body.email,body.password)}
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc))
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc): raise HTTPException(status_code=409,detail="Username or email already registered")
        raise

@app.get("/auth/me")
def me(user=Depends(current_user)): return {"ok":True,"user":user}
@app.post("/vm",status_code=201)
def create_vm(body: VMCreateRequest,user=Depends(current_user)):
    return {"ok":True,"vm":service.create_vm(user["user_id"],body.name)}
@app.get("/vm")
def list_vms(user=Depends(current_user)): return {"ok":True,"vms":service.list_vms(user["user_id"])}
@app.get("/vm/{vm_id}")
def get_vm(vm_id: str,user=Depends(current_user)):
    try: return {"ok":True,"vm":service.get_vm(user["user_id"],vm_id)}
    except AccessDenied as exc: raise HTTPException(status_code=404,detail=str(exc))
@app.post("/vm/{vm_id}/start")
async def start_vm(vm_id: str,user=Depends(current_user)):
    try: return {"ok":True,"vm":await service.start_vm(user["user_id"],vm_id)}
    except AccessDenied as exc: raise HTTPException(status_code=404,detail=str(exc))
    except ProviderNotConfigured as exc: raise HTTPException(status_code=503,detail=str(exc))
@app.post("/vm/{vm_id}/stop")
async def stop_vm(vm_id: str,user=Depends(current_user)):
    try: return {"ok":True,"vm":await service.stop_vm(user["user_id"],vm_id)}
    except AccessDenied as exc: raise HTTPException(status_code=404,detail=str(exc))
    except ProviderNotConfigured as exc: raise HTTPException(status_code=503,detail=str(exc))
@app.post("/vm/{vm_id}/desktop/command")
async def desktop_command(vm_id: str,body: DesktopCommand,user=Depends(current_user)):
    try: return {"ok":True,"result":await service.execute_desktop(user["user_id"],vm_id,body.action,body.params)}
    except AccessDenied as exc: raise HTTPException(status_code=404,detail=str(exc))
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc))
    except ProviderNotConfigured as exc: raise HTTPException(status_code=503,detail=str(exc))
@app.post("/cloud/sync-now")
async def cloud_sync(user=Depends(current_user)):
    try: return {"ok":True,"result":await service.sync_cloud(user["user_id"])}
    except ProviderNotConfigured as exc: raise HTTPException(status_code=503,detail=str(exc))
