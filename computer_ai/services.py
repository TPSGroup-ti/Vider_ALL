from __future__ import annotations
import secrets, uuid
from datetime import datetime, timezone
from typing import Any
from computer_ai.database import Database
from computer_ai.providers import CloudProvider, DesktopExecutor, ProviderNotConfigured, VMProvider
from computer_ai.security import hash_api_key, hash_password, validate_action

class AccessDenied(PermissionError): pass
def utcnow() -> str: return datetime.now(timezone.utc).isoformat()

class ComputerAIService:
    def __init__(self, db: Database, vm_provider: VMProvider | None = None,
                 desktop_executor: DesktopExecutor | None = None, cloud_provider: CloudProvider | None = None):
        self.db, self.vm_provider = db, vm_provider
        self.desktop_executor, self.cloud_provider = desktop_executor, cloud_provider

    def register_user(self, username: str, email: str, password: str) -> dict[str,str]:
        if not username.strip() or not email.strip(): raise ValueError("username and email are required")
        password_hash = hash_password(password)
        api_key = "cai_" + secrets.token_urlsafe(32)
        user_id, now = "usr_" + uuid.uuid4().hex[:16], utcnow()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, 1)",
                         (user_id, username.strip(), email.strip().lower(), password_hash, hash_api_key(api_key), now))
        return {"user_id": user_id, "username": username.strip(), "email": email.strip().lower(), "api_key": api_key}

    def authenticate(self, api_key: str) -> dict[str,Any] | None:
        if not api_key: return None
        with self.db.connect() as conn:
            row = conn.execute("SELECT user_id, username, email, created_at FROM users WHERE api_key_hash=? AND is_active=1",
                               (hash_api_key(api_key),)).fetchone()
        return dict(row) if row else None

    def create_vm(self, user_id: str, name: str) -> dict[str,Any]:
        if not name.strip() or len(name) > 120: raise ValueError("VM name must contain 1-120 characters")
        vm_id, now = "vm_" + uuid.uuid4().hex[:16], utcnow()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO vms VALUES (?, ?, ?, 'stopped', NULL, ?, ?)", (vm_id,user_id,name.strip(),now,now))
        return self.get_vm(user_id, vm_id)

    def get_vm(self, user_id: str, vm_id: str) -> dict[str,Any]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM vms WHERE vm_id=? AND user_id=?", (vm_id,user_id)).fetchone()
        if not row: raise AccessDenied("VM not found or not owned by this user")
        return dict(row)

    def list_vms(self, user_id: str) -> list[dict[str,Any]]:
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM vms WHERE user_id=? ORDER BY created_at DESC",(user_id,))]

    async def start_vm(self, user_id: str, vm_id: str) -> dict[str,Any]:
        vm = self.get_vm(user_id,vm_id)
        if self.vm_provider is None: raise ProviderNotConfigured("No real VM provider configured; VM remains stopped")
        if not vm["provider_instance_id"]:
            created = await self.vm_provider.create(vm)
            instance_id = created.get("provider_instance_id")
            if not instance_id: raise RuntimeError("VM provider did not return provider_instance_id")
            with self.db.connect() as conn:
                conn.execute("UPDATE vms SET provider_instance_id=?, status='stopped', updated_at=? WHERE vm_id=? AND user_id=?",
                             (instance_id,utcnow(),vm_id,user_id))
            vm = self.get_vm(user_id,vm_id)
        result = await self.vm_provider.start(vm)
        if result.get("status") != "running": raise RuntimeError("VM provider did not confirm running state")
        with self.db.connect() as conn:
            conn.execute("UPDATE vms SET status='running', updated_at=? WHERE vm_id=? AND user_id=?",(utcnow(),vm_id,user_id))
        return self.get_vm(user_id,vm_id)

    async def stop_vm(self, user_id: str, vm_id: str) -> dict[str,Any]:
        vm = self.get_vm(user_id,vm_id)
        if self.vm_provider is None or not vm["provider_instance_id"]:
            raise ProviderNotConfigured("No provisioned VM provider instance exists")
        result = await self.vm_provider.stop(vm)
        if result.get("status") != "stopped": raise RuntimeError("VM provider did not confirm stopped state")
        with self.db.connect() as conn:
            conn.execute("UPDATE vms SET status='stopped', updated_at=? WHERE vm_id=? AND user_id=?",(utcnow(),vm_id,user_id))
        return self.get_vm(user_id,vm_id)

    async def execute_desktop(self, user_id: str, vm_id: str, action: str, params: dict[str,Any]) -> dict[str,Any]:
        vm = self.get_vm(user_id,vm_id)
        if vm["status"] != "running" or not vm["provider_instance_id"]:
            raise ProviderNotConfigured("A running, provider-backed VM is required")
        if self.desktop_executor is None: raise ProviderNotConfigured("No remote desktop executor configured")
        safe = validate_action(action,params)
        result = await self.desktop_executor.execute(vm["provider_instance_id"],safe["action"],safe["params"])
        with self.db.connect() as conn:
            conn.execute("INSERT INTO audit_log VALUES (?, ?, ?, ?, ?, ?)",
                         ("evt_"+uuid.uuid4().hex[:16],user_id,vm_id,action,"completed",utcnow()))
        return result

    async def sync_cloud(self, user_id: str) -> dict[str,Any]:
        if self.cloud_provider is None: raise ProviderNotConfigured("No cloud storage provider configured; no files were synced")
        result = await self.cloud_provider.sync(user_id)
        if result.get("status") != "completed": raise RuntimeError("Cloud provider did not confirm sync completion")
        return result
