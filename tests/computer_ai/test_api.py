from fastapi.testclient import TestClient

def test_api_requires_api_key():
    from computer_ai.api import app
    assert TestClient(app).get("/auth/me").status_code == 401

def test_register_create_vm_and_fail_closed_without_provider(tmp_path):
    from computer_ai.database import Database
    from computer_ai.services import ComputerAIService
    import computer_ai.api as api
    api.service = ComputerAIService(Database(str(tmp_path / "api.db")))
    client = TestClient(api.app)
    registered = client.post("/auth/register",json={"username":"api-owner","email":"api-owner@example.test","password":"secure-password-123"})
    assert registered.status_code == 201
    headers = {"X-API-Key":registered.json()["api_key"]}
    created = client.post("/vm",json={"name":"Test desktop"},headers=headers)
    assert created.status_code == 201
    vm_id = created.json()["vm"]["vm_id"]
    assert client.get(f"/vm/{vm_id}",headers={"X-API-Key":"invalid"}).status_code == 401
    assert client.post(f"/vm/{vm_id}/start",headers=headers).status_code == 503
    assert client.get(f"/vm/{vm_id}",headers=headers).json()["vm"]["status"] == "stopped"
