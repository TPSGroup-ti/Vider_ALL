
# -*- coding: utf-8 -*-
"""
🌐 GITHUB AUTO API — สำหรับเชื่อมต่อกับ LLM / ระบบภายนอก
"""
from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
from github_auto_main import GitHubAutoCore

app = FastAPI(title="🚀 GitHub Auto API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

ga = GitHubAutoCore()

@app.get("/")
def home():
    return {"name": "🚀 GitHub Auto API", "version": "1.0.0", "status": "✅ ONLINE"}

@app.post("/repo/fetch")
def fetch_repo(repo_url: str = Body(...)):
    return ga.fetch_repository(repo_url)

@app.post("/skill/create")
def create_skill(repo_id: str = Body(...), skill_name: str = Body(...), skill_desc: str = Body("")):
    return ga.create_skill(repo_id, skill_name, skill_desc)

@app.post("/workflow/create")
def create_workflow(wf_name: str = Body(...), wf_desc: str = Body(""), steps: list = Body(...)):
    return ga.create_workflow(wf_name, wf_desc, steps)

@app.post("/permission/set")
def set_permission(resource_id: str = Body(...), user_id: str = Body(...), permission: str = Body(...)):
    return ga.set_permission(resource_id, user_id, permission)

@app.get("/all")
def get_all():
    return ga.get_all()
