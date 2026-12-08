
# -*- coding: utf-8 -*-
"""
🚀 GITHUB AUTO — ระบบดึง, วิเคราะห์, ติดตั้ง, สร้าง Skill และ Workflow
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


class GitHubAutoCore:
    def __init__(self, base_dir: str = "./github_auto_storage"):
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
    # 🔍 ดึงข้อมูลรีโปจาก GitHub
    # ==========================================
    def fetch_repository(self, repo_url: str) -> Dict:
        try:
            if repo_url.startswith("https://github.com/"):
                clean_url = repo_url.replace("https://github.com/", "").replace(".git", "")
                parts = clean_url.split("/")
                owner, repo_name = parts[0], parts[1]
                api_url = f"https://api.github.com/repos/{owner}/{repo_name}"
                
                response = requests.get(api_url, timeout=30)
                if response.status_code == 200:
                    repo_data = response.json()
                    repo_id = f"repo_{uuid.uuid4().hex[:10]}"
                    
                    self.repositories[repo_id] = {
                        "id": repo_id,
                        "url": repo_url,
                        "owner": owner,
                        "name": repo_name,
                        "description": repo_data.get("description", ""),
                        "stars": repo_data.get("stargazers_count", 0),
                        "language": repo_data.get("language", ""),
                        "fetched_at": datetime.now().isoformat()
                    }
                    self._save_all()
                    return {"ok": True, "repo_id": repo_id, "info": self.repositories[repo_id]}
                else:
                    return {"ok": False, "error": f"สถานะ GitHub API: {response.status_code}"}
            else:
                return {"ok": False, "error": "ลิงก์ไม่ใช่ GitHub"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    
    # ==========================================
    # 🧩 สร้าง Skill จากรีโป
    # ==========================================
    def create_skill(self, repo_id: str, skill_name: str, skill_desc: str = "") -> Dict:
        if repo_id not in self.repositories:
            return {"ok": False, "error": "ไม่พบรีโปที่ระบุ"}
        
        skill_id = f"skill_{uuid.uuid4().hex[:10]}"
        self.skills[skill_id] = {
            "id": skill_id,
            "name": skill_name,
            "description": skill_desc,
            "source_repo": repo_id,
            "created_at": datetime.now().isoformat()
        }
        self._save_all()
        return {"ok": True, "skill_id": skill_id, "skill": self.skills[skill_id]}
    
    # ==========================================
    # 📋 สร้าง Workflow
    # ==========================================
    def create_workflow(self, wf_name: str, wf_desc: str, steps: List[Dict]) -> Dict:
        wf_id = f"wf_{uuid.uuid4().hex[:10]}"
        self.workflows[wf_id] = {
            "id": wf_id,
            "name": wf_name,
            "description": wf_desc,
            "steps": steps,
            "created_at": datetime.now().isoformat()
        }
        self._save_all()
        return {"ok": True, "workflow_id": wf_id, "workflow": self.workflows[wf_id]}
    
    # ==========================================
    # 🔐 จัดการสิทธิ์การเข้าใช้งาน
    # ==========================================
    def set_permission(self, resource_id: str, user_id: str, permission: str) -> Dict:
        if resource_id not in self.access_control:
            self.access_control[resource_id] = {}
        self.access_control[resource_id][user_id] = permission
        self._save_all()
        return {"ok": True, "message": f"✅ ตั้งสิทธิ์ {permission} สำเร็จ"}
    
    def check_permission(self, resource_id: str, user_id: str, required: str) -> bool:
        if resource_id not in self.access_control:
            return False
        return self.access_control[resource_id].get(user_id, "none") == required
    
    # ==========================================
    # 📊 แสดงรายการทั้งหมด
    # ==========================================
    def get_all(self) -> Dict:
        return {
            "repositories": list(self.repositories.values()),
            "skills": list(self.skills.values()),
            "workflows": list(self.workflows.values()),
            "access_control": self.access_control
        }


# ==========================================
# 🚀 การทดสอบระบบ
# ==========================================
if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════╗
║                🚀 GITHUB AUTO กำลังเริ่มทำงาน...               ║
║              ดึงรีโป · สร้าง Skill · สร้าง Workflow            ║
║                     Vider | TPS Group                          ║
╚══════════════════════════════════════════════════════════════╝
""")
    
    ga = GitHubAutoCore()
    
    # 📥 ทดสอบดึงรีโป
    test_result = ga.fetch_repository("https://github.com/TPSGroup-ti/Deploy-Auto")
    print("\n📥 ผลการดึงรีโป:")
    print(json.dumps(test_result, ensure_ascii=False, indent=2))
    
    if test_result["ok"]:
        rid = test_result["repo_id"]
        
        # 🧩 สร้าง Skill
        skill_result = ga.create_skill(
            repo_id=rid,
            skill_name="Deploy Auto Skill",
            skill_desc="ระบบ Deploy อัตโนมัติสำหรับโปรเจกต์ต่างๆ"
        )
        print("\n🧩 ผลการสร้าง Skill:")
        print(json.dumps(skill_result, ensure_ascii=False, indent=2))
        
        # 📋 สร้าง Workflow
        wf_result = ga.create_workflow(
            wf_name="ขั้นตอนการ Deploy",
            wf_desc="ขั้นตอนการนำรีโปไป Deploy",
            steps=[
                {"ลำดับ": 1, "การกระทำ": "ดึงรีโปจาก GitHub"},
                {"ลำดับ": 2, "การกระทำ": "ตรวจสอบไฟล์ที่จำเป็น"},
                {"ลำดับ": 3, "การกระทำ": "ติดตั้งแพ็กเกจ"},
                {"ลำดับ": 4, "การกระทำ": "รันระบบ"}
            ]
        )
        print("\n📋 ผลการสร้าง Workflow:")
        print(json.dumps(wf_result, ensure_ascii=False, indent=2))
    
    # 📊 แสดงทุกอย่างในระบบ
    print("\n📊 รายการทั้งหมดในระบบ GitHub Auto:")
    print(json.dumps(ga.get_all(), ensure_ascii=False, indent=2))
