

# -*- coding: utf-8 -*-
"""
🚀 GITHUB AUTO — ระบบดึง, วิเคราะห์, ติดตั้ง และสร้าง Skill / Workflow
สร้างโดย Vider | TPS Group
เวอร์ชัน: 1.0.0
"""

import os
import json
import time
import uuid
import requests
import subprocess
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path


class GitHubAuto:
    def __init__(self, base_dir: str = "./github_auto_data"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(exist_ok=True)
        
        self.repos_file = self.base_dir / "repositories.json"
        self.skills_file = self.base_dir / "skills.json"
        self.workflows_file = self.base_dir / "workflows.json"
        self.access_file = self.base_dir / "access_control.json"
        
        self.repositories = self._load_json(self.repos_file, {})
        self.skills = self._load_json(self.skills_file, {})
        self.workflows = self._load_json(self.workflows_file, {})
        self.access_control = self._load_json(self.access_file, {})
    
    def _load_json(self, path: Path, default: Any) -> Any:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return default
    
    def _save_json(self, path: Path, data: Any):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _save_all(self):
        self._save_json(self.repos_file, self.repositories)
        self._save_json(self.skills_file, self.skills)
        self._save_json(self.workflows_file, self.workflows)
        self._save_json(self.access_file, self.access_control)
    
    # ==========================================
    # 🔍 ค้นหาและดึงข้อมูลจาก GitHub
    # ==========================================
    
    def fetch_github_repo(self, repo_url: str) -> Dict:
        """📥 ดึงข้อมูลรีโปจาก GitHub"""
        try:
            if repo_url.startswith("https://github.com/"):
                parts = repo_url.replace("https://github.com/", "").replace(".git", "").split("/")
                owner, repo_name = parts[0], parts[1]
                api_url = f"https://api.github.com/repos/{owner}/{repo_name}"
                
                resp = requests.get(api_url, timeout=30)
                if resp.status_code == 200:
                    data = resp.json()
                    repo_id = f"repo_{uuid.uuid4().hex[:10]}"
                    
                    self.repositories[repo_id] = {
                        "id": repo_id,
                        "url": repo_url,
                        "owner": owner,
                        "name": repo_name,
                        "description": data.get("description", ""),
                        "stars": data.get("stargazers_count", 0),
                        "fetched_at": datetime.now().isoformat()
                    }
                    self._save_all()
                    
                    return {
                        "ok": True,
                        "repo_id": repo_id,
                        "data": self.repositories[repo_id]
                    }
                else:
                    return {"ok": False, "error": f"GitHub API Status: {resp.status_code}"}
            else:
                return {"ok": False, "error": "ลิงก์ไม่ใช่ GitHub"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    
    # ==========================================
    # ⚙️ สร้าง Skill จากระบบที่ดึงมา
    # ==========================================
    
    def create_skill_from_repo(self, repo_id: str, skill_name: str, skill_description: str = "") -> Dict:
        """🧩 สร้าง Skill จากรีโปที่ดึงมา"""
        if repo_id not in self.repositories:
            return {"ok": False, "error": "ไม่พบรีโป"}
        
        skill_id = f"skill_{uuid.uuid4().hex[:10]}"
        self.skills[skill_id] = {
            "id": skill_id,
            "name": skill_name,
            "description": skill_description,
            "source_repo_id": repo_id,
            "created_at": datetime.now().isoformat()
        }
        self._save_all()
        
        return {"ok": True, "skill_id": skill_id, "skill": self.skills[skill_id]}
    
    # ==========================================
    # 📜 สร้าง Workflow
    # ==========================================
    
    def create_workflow(self, workflow_name: str, steps: List[Dict], description: str = "") -> Dict:
        """📋 สร้าง Workflow การทำงาน"""
        workflow_id = f"wf_{uuid.uuid4().hex[:10]}"
        self.workflows[workflow_id] = {
            "id": workflow_id,
            "name": workflow_name,
            "description": description,
            "steps": steps,
            "created_at": datetime.now().isoformat()
        }
        self._save_all()
        
        return {"ok": True, "workflow_id": workflow_id, "workflow": self.workflows[workflow_id]}
    
    # ==========================================
    # 🔐 จัดการสิทธิ์การเข้าใช้งาน
    # ==========================================
    
    def set_access_control(self, resource_id: str, user_id: str, permission: str) -> Dict:
        """🔐 ตั้งสิทธิ์การเข้าใช้งาน"""
        if resource_id not in self.access_control:
            self.access_control[resource_id] = {}
        
        self.access_control[resource_id][user_id] = permission
        self._save_all()
        
        return {"ok": True, "message": f"ตั้งสิทธิ์ {permission} สำหรับ {user_id} สำเร็จ"}
    
    def check_access(self, resource_id: str, user_id: str, required_permission: str) -> bool:
        """✅ ตรวจสอบสิทธิ์"""
        if resource_id not in self.access_control:
            return False
        return self.access_control[resource_id].get(user_id, "none") == required_permission
    
    # ==========================================
    # 📋 แสดงรายการ
    # ==========================================
    
    def list_all(self) -> Dict:
        return {
            "repositories": list(self.repositories.values()),
            "skills": list(self.skills.values()),
            "workflows": list(self.workflows.values()),
            "access": self.access_control
        }


# ==========================================
# 🚀 ตัวอย่างการใช้งาน
# ==========================================
if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════╗
║              🚀 GITHUB AUTO — กำลังเริ่มทำงาน...               ║
║               ดึง, สร้าง Skill, สร้าง Workflow                 ║
║                     Vider | TPS Group                          ║
╚══════════════════════════════════════════════════════════════╝
""")
    
    # สร้างออบเจกต์ระบบ
    ga = GitHubAuto()
    
    # 📥 ตัวอย่าง: ดึงรีโปจาก GitHub
    repo_result = ga.fetch_github_repo("https://github.com/TPSGroup-ti/Deploy-Auto")
    print("\n📥 ผลการดึงรีโป:")
    print(json.dumps(repo_result, ensure_ascii=False, indent=2))
    
    if repo_result["ok"]:
        repo_id = repo_result["repo_id"]
        
        # 🧩 สร้าง Skill จากรีโป
        skill_result = ga.create_skill_from_repo(
            repo_id=repo_id,
            skill_name="Deploy Auto Skill",
            skill_description="ระบบ Deploy อัตโนมัติ"
        )
        print("\n🧩 ผลการสร้าง Skill:")
        print(json.dumps(skill_result, ensure_ascii=False, indent=2))
        
        # 📋 สร้าง Workflow
        workflow_result = ga.create_workflow(
            workflow_name="Deploy Workflow",
            description="ขั้นตอนการ Deploy ระบบ",
            steps=[
                {"step": 1, "action": "ดึงรีโป"},
                {"step": 2, "action": "ติดตั้งแพ็กเกจ"},
                {"step": 3, "action": "รันระบบ"}
            ]
        )
        print("\n📋 ผลการสร้าง Workflow:")
        print(json.dumps(workflow_result, ensure_ascii=False, indent=2))
    
    # 📋 แสดงทั้งหมด
    print("\n📋 รายการทั้งหมดในระบบ:")
    print(json.dumps(ga.list_all(), ensure_ascii=False, indent=2))
