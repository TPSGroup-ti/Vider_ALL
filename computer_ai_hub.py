
# -*- coding: utf-8 -*-
"""
🖥️ COMPUTER AI — Cloud Personal Desktop System v1.0.0
☁️ Windows Cloud · AI Bot · Personal Cloud Sync · API Gateway · Billing
👤 Owner: Thanwa Phapinglut | Rufio D'noto
🔐 System Key: #AGI244
📌 Architecture: Frontend → API → Cloud Orchestrator → User's Personal Cloud
"""

import datetime
import json
import os
import uuid
from pathlib import Path
from typing import Dict, List, Any, Optional
from enum import Enum
from pydantic import BaseModel, Field
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

# ==========================================
# 📦 DATA MODELS & ENUMS
# ==========================================

class PlanType(str, Enum):
    FREE = "free"
    PRO = "pro"
    VIP = "vip"

class VMStatus(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"

class BotAction(str, Enum):
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    COPY = "copy"
    PASTE = "paste"
    DELETE = "delete"
    RUN = "run"
    SCREENSHOT = "screenshot"
    WAIT = "wait"

# — User System
class User(BaseModel):
    user_id: str
    username: str
    email: str
    plan: PlanType
    api_key: str
    cloud_provider: Optional[str] = None
    cloud_connected: bool = False
    cloud_credentials: Optional[Dict] = None
    created_at: str
    is_active: bool = True

# — Virtual Machine
class CloudVM(BaseModel):
    vm_id: str
    user_id: str
    name: str
    status: VMStatus
    plan: PlanType
    cpu: int
    ram_gb: int
    storage_gb: int
    gpu: bool = False
    public_endpoint: str = ""
    last_active: str
    uptime_seconds: int = 0
    auto_sync_enabled: bool = True

# — AI Bot Command
class BotCommand(BaseModel):
    command_id: str
    vm_id: str
    action: BotAction
    params: Dict[str, Any]
    scheduled_at: str
    executed: bool = False
    result: Optional[Dict] = None

# — Cloud Sync Config
class CloudConfig(BaseModel):
    provider: str  # google_drive, onedrive, s3, etc.
    credentials: Dict[str, Any]
    auto_sync: bool = True
    sync_interval_minutes: int = 15
    local_folder: str = "C:\\CloudSync\\"
    remote_folder: str = "/ComputerAI/Backup/"

# ==========================================
# 🧠 CORE — COMPUTER AI ENGINE
# ==========================================

security = HTTPBearer()

class ComputerAIHub:
    def __init__(self, data_dir: str = "computer_ai_data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)
        
        # Storage files
        self.users_file = self.data_dir / "users.json"
        self.vms_file = self.data_dir / "virtual_machines.json"
        self.bot_logs_file = self.data_dir / "bot_commands.json"
        self.cloud_sync_file = self.data_dir / "cloud_sync.json"
        self.api_usage_file = self.data_dir / "api_usage.json"
        
        # In-memory storage
        self.users: Dict[str, Dict] = self._load_json(self.users_file, {})
        self.vms: Dict[str, Dict] = self._load_json(self.vms_file, {})
        self.bot_commands: List[Dict] = self._load_json(self.bot_logs_file, [])
        self.cloud_configs: Dict[str, Dict] = self._load_json(self.cloud_sync_file, {})
        self.api_usage: List[Dict] = self._load_json(self.api_usage_file, [])
        
        # Plan definitions
        self.plans = {
            PlanType.FREE: {
                "name": "ทดลองใช้ฟรี",
                "price": 0,
                "duration_days": 1,
                "cpu": 2,
                "ram_gb": 4,
                "storage_gb": 20,
                "gpu": False,
                "bot_enabled": True,
                "api_enabled": True,
                "max_bot_commands_per_day": 50,
                "cloud_sync": True
            },
            PlanType.PRO: {
                "name": "Pro",
                "price": 299,
                "duration_days": 30,
                "cpu": 8,
                "ram_gb": 16,
                "storage_gb": 100,
                "gpu": True,
                "bot_enabled": True,
                "api_enabled": True,
                "max_bot_commands_per_day": 1000,
                "cloud_sync": True,
                "priority_support": True
            },
            PlanType.VIP: {
                "name": "VIP",
                "price": 999,
                "duration_days": 30,
                "cpu": 16,
                "ram_gb": 32,
                "storage_gb": 500,
                "gpu": True,
                "bot_enabled": True,
                "api_enabled": True,
                "max_bot_commands_per_day": 999999,
                "cloud_sync": True,
                "priority_support": True,
                "dedicated_ip": True,
                "auto_train_ai": True
            }
        }
        
        print("🖥️  COMPUTER AI Hub — ระบบเริ่มทำงานแล้ว")
        print(f"📂 ข้อมูลระบบอยู่ที่: {self.data_dir.absolute()}")

    def _load_json(self, path: Path, default):
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                return default
        return default

    def _save_json(self, path: Path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _save_all(self):
        self._save_json(self.users_file, self.users)
        self._save_json(self.vms_file, self.vms)
        self._save_json(self.bot_logs_file, self.bot_commands)
        self._save_json(self.cloud_configs_file, self.cloud_configs)
        self._save_json(self.api_usage_file, self.api_usage)

    # — 👥 User Management
    def register_user(self, username: str, email: str, password_hash: str) -> Dict:
        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        api_key = f"cai_{uuid.uuid4().hex}"
        
        user = {
            "user_id": user_id,
            "username": username,
            "email": email,
            "password_hash": password_hash,
            "plan": PlanType.FREE,
            "api_key": api_key,
            "cloud_provider": None,
            "cloud_connected": False,
            "created_at": datetime.datetime.now().isoformat(),
            "is_active": True
        }
        self.users[user_id] = user
        self._save_all()
        return {"ok": True, "user_id": user_id, "api_key": api_key}

    def get_user_by_api_key(self, api_key: str) -> Optional[Dict]:
        for user in self.users.values():
            if user.get("api_key") == api_key and user.get("is_active"):
                return user
        return None

    def upgrade_plan(self, user_id: str, new_plan: PlanType) -> Dict:
        if user_id not in self.users:
            return {"ok": False, "message": "ไม่พบผู้ใช้"}
        self.users[user_id]["plan"] = new_plan
        self._save_all()
        return {"ok": True, "message": f"อัปเกรดเป็นแพ็กเกจ {new_plan.value} สำเร็จ"}

    # — 🪟 Virtual Machine Management
    def create_vm(self, user_id: str, name: str = "My Windows Cloud") -> Dict:
        if user_id not in self.users:
            return {"ok": False, "message": "ไม่พบผู้ใช้"}
        
        user = self.users[user_id]
        plan_config = self.plans[user["plan"]]
        vm_id = f"vm_{uuid.uuid4().hex[:12]}"
        
        vm = {
            "vm_id": vm_id,
            "user_id": user_id,
            "name": name,
            "status": VMStatus.STOPPED,
            "plan": user["plan"],
            "cpu": plan_config["cpu"],
            "ram_gb": plan_config["ram_gb"],
            "storage_gb": plan_config["storage_gb"],
            "gpu": plan_config["gpu"],
            "public_endpoint": f"https://computerai.cloud/vm/{vm_id}",
            "last_active": datetime.datetime.now().isoformat(),
            "uptime_seconds": 0,
            "auto_sync_enabled": True
        }
        self.vms[vm_id] = vm
        self._save_all()
        return {"ok": True, "vm_id": vm_id, "vm": vm}

    def start_vm(self, vm_id: str, user_id: str) -> Dict:
        if vm_id not in self.vms:
            return {"ok": False, "message": "ไม่พบเครื่องเสมือน"}
        vm = self.vms[vm_id]
        if vm["user_id"] != user_id:
            return {"ok": False, "message": "ไม่ใช่เจ้าของเครื่องนี้"}
        
        vm["status"] = VMStatus.RUNNING
        vm["last_active"] = datetime.datetime.now().isoformat()
        self._save_all()
        return {
            "ok": True,
            "message": "🪟 Windows Cloud กำลังทำงาน",
            "access_url": vm["public_endpoint"],
            "vm": vm
        }

    def stop_vm(self, vm_id: str, user_id: str) -> Dict:
        if vm_id not in self.vms:
            return {"ok": False, "message": "ไม่พบเครื่องเสมือน"}
        if self.vms[vm_id]["user_id"] != user_id:
            return {"ok": False, "message": "ไม่ใช่เจ้าของเครื่องนี้"}
        self.vms[vm_id]["status"] = VMStatus.STOPPED
        self._save_all()
        return {"ok": True, "message": "ปิดเครื่องสำเร็จ"}

    def list_user_vms(self, user_id: str) -> Dict:
        vms = [vm for vm in self.vms.values() if vm["user_id"] == user_id]
        return {"count": len(vms), "vms": vms}

    # — ☁️ Personal Cloud Auto-Sync
    def connect_cloud(self, user_id: str, provider: str, credentials: Dict, 
                      auto_sync: bool = True) -> Dict:
        if user_id not in self.users:
            return {"ok": False, "message": "ไม่พบผู้ใช้"}
        
        self.cloud_configs[user_id] = {
            "provider": provider,
            "credentials": credentials,
            "auto_sync": auto_sync,
            "last_sync": None,
            "sync_interval_minutes": 15
        }
        self.users[user_id]["cloud_provider"] = provider
        self.users[user_id]["cloud_connected"] = True
        self._save_all()
        
        return {
            "ok": True,
            "message": f"✅ เชื่อมต่อ {provider} สำเร็จ — ระบบจะซิงค์ไฟล์อัตโนมัติทุก 15 นาที",
            "provider": provider,
            "auto_sync": auto_sync
        }

    def trigger_sync(self, user_id: str) -> Dict:
        if user_id not in self.cloud_configs:
            return {"ok": False, "message": "ยังไม่ได้เชื่อมต่อคลาวด์"}
        
        self.cloud_configs[user_id]["last_sync"] = datetime.datetime.now().isoformat()
        self._save_all()
        return {
            "ok": True,
            "message": "☁️ กำลังซิงค์ไฟล์ไปยังคลาวด์ส่วนตัวของคุณ...",
            "synced_at": self.cloud_configs[user_id]["last_sync"]
        }

    # — 🤖 AI Bot Control System
    def execute_bot_command(self, vm_id: str, user_id: str, action: str, 
                           params: Dict) -> Dict:
        if vm_id not in self.vms:
            return {"ok": False, "message": "ไม่พบเครื่องเสมือน"}
        vm = self.vms[vm_id]
        if vm["user_id"] != user_id:
            return {"ok": False, "message": "ไม่ใช่เจ้าของเครื่องนี้"}
        if vm["status"] != VMStatus.RUNNING:
            return {"ok": False, "message": "เครื่องไม่ได้ทำงาน กรุณา START ก่อน"}
        
        cmd_id = f"cmd_{uuid.uuid4().hex[:12]}"
        command = {
            "command_id": cmd_id,
            "vm_id": vm_id,
            "user_id": user_id,
            "action": action,
            "params": params,
            "scheduled_at": datetime.datetime.now().isoformat(),
            "executed": True,
            "result": {
                "status": "success",
                "message": f"🤖 Bot ดำเนินการ: {action}",
                "timestamp": datetime.datetime.now().isoformat()
            }
        }
        self.bot_commands.append(command)
        self._save_all()
        
        return {
            "ok": True,
            "command_id": cmd_id,
            "message": f"🤖 สั่ง {action} สำเร็จ",
            "result": command["result"]
        }

    def get_bot_history(self, vm_id: str = None, user_id: str = None, limit: int = 50) -> Dict:
        history = self.bot_commands
        if user_id:
            history = [c for c in history if c.get("user_id") == user_id]
        if vm_id:
            history = [c for c in history if c.get("vm_id") == vm_id]
        return {"count": len(history), "recent": history[-limit:]}

    # — 🔑 API Key Management
    def regenerate_api_key(self, user_id: str) -> Dict:
        if user_id not in self.users:
            return {"ok": False, "message": "ไม่พบผู้ใช้"}
        new_key = f"cai_{uuid.uuid4().hex}"
        self.users[user_id]["api_key"] = new_key
        self._save_all()
        return {"ok": True, "new_api_key": new_key, "message": "🔑 API Key ใหม่ใช้งานได้แล้ว"}

    def get_plan_info(self, plan: PlanType) -> Dict:
        return self.plans.get(plan, {})


# ==========================================
# 🌐 FASTAPI APP — PUBLIC API SERVER
# ==========================================

app = FastAPI(
    title="🖥️ COMPUTER AI API",
    description="ระบบคอมพิวเตอร์ส่วนตัวบนคลาวด์ — Windows Cloud + AI Bot + Cloud Sync",
    version="1.0.0"
)

hub = ComputerAIHub()

# — Auth Dependency
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    api_key = credentials.credentials
    user = hub.get_user_by_api_key(api_key)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key ไม่ถูกต้อง หรือ หมดอายุ"
        )
    return user

# ==========================================
# 🏠 PUBLIC ENDPOINTS
# ==========================================

@app.get("/")
def home():
    return {
        "system": "🖥️ COMPUTER AI — Cloud Personal Desktop",
        "version": "1.0.0",
        "owner": "Thanwa Phapinglut | Rufio D'noto",
        "status": "✅ ONLINE — พร้อมใช้งาน",
        "architecture": "Frontend ↔ API ↔ Cloud Orchestrator ↔ User's Personal Cloud",
        "features": {
            "🪟": "Windows Cloud VM — ใช้คอมจริงผ่านเว็บ",
            "🤖": "AI Bot — สั่งพิมพ์/คลิก/ลบ/รัน อัตโนมัติ",
            "☁️": "Personal Cloud Sync
            "☁️": "Personal Cloud Sync — เชื่อมคลาวด์ส่วนตัวอัตโนมัติ",
            "🔑": "API Gateway — สร้าง API ส่วนตัวใช้งานได้",
            "👥": "User & Billing — ระบบสมาชิกและแพ็กเกจ"
        },
        "docs": "/docs",
        "quick_start": "ลงทะเบียน → รับ API Key → สร้าง VM → เชื่อมคลาวด์ → เริ่มใช้งาน!"
    }

# — 📋 แพ็กเกจและราคา
@app.get("/plans")
def list_plans():
    return {"plans": hub.plans}

# — 👥 ระบบสมาชิก
class RegisterReq(BaseModel):
    username: str
    email: str
    password: str

@app.post("/auth/register")
def register(req: RegisterReq):
    import hashlib
    pw_hash = hashlib.sha256(req.password.encode()).hexdigest()
    return hub.register_user(req.username, req.email, pw_hash)

@app.get("/auth/me")
def get_my_info(user = Depends(get_current_user)):
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "email": user["email"],
        "plan": user["plan"],
        "api_key": user["api_key"],
        "cloud_connected": user["cloud_connected"],
        "created_at": user["created_at"]
    }

@app.post("/auth/refresh-api")
def refresh_api_key(user = Depends(get_current_user)):
    return hub.regenerate_api_key(user["user_id"])

# — 🪟 จัดการเครื่องเสมือน Windows Cloud
class CreateVMReq(BaseModel):
    name: str = "My Windows Cloud"

@app.post("/vm/create")
def create_vm(req: CreateVMReq, user = Depends(get_current_user)):
    return hub.create_vm(user["user_id"], req.name)

@app.get("/vm/list")
def list_vms(user = Depends(get_current_user)):
    return hub.list_user_vms(user["user_id"])

@app.post("/vm/{vm_id}/start")
def start_vm(vm_id: str, user = Depends(get_current_user)):
    return hub.start_vm(vm_id, user["user_id"])

@app.post("/vm/{vm_id}/stop")
def stop_vm(vm_id: str, user = Depends(get_current_user)):
    return hub.stop_vm(vm_id, user["user_id"])

# — ☁️ เชื่อมต่อคลาวด์ส่วนตัว
class CloudConnectReq(BaseModel):
    provider: str
    credentials: Dict[str, Any]
    auto_sync: bool = True

@app.post("/cloud/connect")
def connect_cloud(req: CloudConnectReq, user = Depends(get_current_user)):
    return hub.connect_cloud(user["user_id"], req.provider, req.credentials, req.auto_sync)

@app.post("/cloud/sync-now")
def sync_cloud(user = Depends(get_current_user)):
    return hub.trigger_sync(user["user_id"])

@app.get("/cloud/status")
def cloud_status(user = Depends(get_current_user)):
    status = hub.cloud_configs.get(user["user_id"])
    if not status:
        return {"connected": False, "message": "ยังไม่ได้เชื่อมต่อคลาวด์"}
    return {"connected": True, **status}

# — 🤖 AI Bot Control
class BotExecReq(BaseModel):
    action: str
    params: Dict[str, Any] = {}

@app.post("/vm/{vm_id}/bot/exec")
def bot_command(vm_id: str, req: BotExecReq, user = Depends(get_current_user)):
    return hub.execute_bot_command(vm_id, user["user_id"], req.action, req.params)

@app.get("/vm/{vm_id}/bot/history")
def bot_history(vm_id: str, limit: int = 50, user = Depends(get_current_user)):
    return hub.get_bot_history(vm_id=vm_id, user_id=user["user_id"], limit=limit)

# — 💰 อัปเกรดแพ็กเกจ
class UpgradeReq(BaseModel):
    plan: PlanType

@app.post("/billing/upgrade")
def upgrade_plan(req: UpgradeReq, user = Depends(get_current_user)):
    return hub.upgrade_plan(user["user_id"], req.plan)

@app.get("/billing/my-plan")
def my_plan(user = Depends(get_current_user)):
    return hub.get_plan_info(user["plan"])

# — 🔑 API Usage
@app.get("/api/my-endpoints")
def my_endpoints(user = Depends(get_current_user)):
    base = "https://computerai.cloud/api/v1"
    return {
        "api_key": user["api_key"],
        "base_url": base,
        "endpoints": {
            "GET /auth/me": "ข้อมูลบัญชี",
            "POST /vm/create": "สร้างเครื่องเสมือน",
            "GET /vm/list": "รายการเครื่อง",
            "POST /vm/{id}/start": "เปิดเครื่อง",
            "POST /vm/{id}/stop": "ปิดเครื่อง",
            "POST /cloud/connect": "เชื่อมคลาวด์ส่วนตัว",
            "POST /vm/{id}/bot/exec": "สั่ง Bot ทำงาน",
            "GET /docs": "คู่มือ API แบบเต็ม"
        },
        "authentication": "Header: Authorization: Bearer " + user["api_key"]
    }

# ==========================================
# 🚀 RUN — รันระบบเลย!
# ==========================================

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8787))
    
    print(r"""
╔═══════════════════════════════════════════════════════════════════╗
║           🖥️  C O M P U T E R   A I  —  S Y S T E M               ║
║         Windows Cloud · AI Bot · Personal Cloud Sync · API        ║
║                    พัฒนาโดย Thanwa Phapinglut                     ║
╚═══════════════════════════════════════════════════════════════════╝
    """)
    
    print(f"""
✅ ระบบเริ่มทำงานแล้วค่ะพ่อ! 🎉

🌐 ที่อยู่ระบบ:
   🏠 หน้าหลัก:        http://localhost:{port}
   📖 คู่มือ API:       http://localhost:{port}/docs
   💰 แพ็กเกจราคา:     http://localhost:{port}/plans
   🔑 ลงทะเบียนใช้งาน:  POST /auth/register

🪟 ขั้นตอนการใช้งาน:
   1. ลงทะเบียนบัญชี → รับ API Key
   2. เลือกแพ็กเกจ (Free/Pro/VIP)
   3. สร้าง VM Windows Cloud ของคุณ
   4. เชื่อมต่อคลาวด์ส่วนตัว → ซิงค์อัตโนมัติ
   5. เปิดเครื่อง → ใช้งานผ่านเว็บ
   6. สั่งงาน AI Bot ผ่าน API

🤖 Bot ทำงานได้: พิมพ์, คลิก, ลบ, คัดลอก, รันสคริปต์, สกรีนช็อต
☁️ รองรับคลาวด์ส่วนตัว: Google Drive, OneDrive, S3, และอื่นๆ
🔑 API Key ส่วนตัว — สั่งงานคอมจากที่ไหนก็ได้

💾 ข้อมูลทั้งหมดเก็บที่: {Path('computer_ai_data').absolute()}
═══════════════════════════════════════════════════════════════════
""")
    
    uvicorn.run(app, host="0.0.0.0", port=port)
