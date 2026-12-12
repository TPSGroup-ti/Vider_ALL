import pytest

from computer_ai.database import Database
from computer_ai.services import ComputerAIService, ProviderNotConfigured, AccessDenied


class FakeVMProvider:
    def __init__(self):
        self.state = {}

    async def create(self, vm):
        self.state[vm["vm_id"]] = "stopped"
        return {"provider_instance_id": "fake-123", "status": "stopped"}

    async def start(self, vm):
        self.state[vm["vm_id"]] = "running"
        return {"provider_instance_id": "fake-123", "status": "running"}

    async def stop(self, vm):
        self.state[vm["vm_id"]] = "stopped"
        return {"provider_instance_id": "fake-123", "status": "stopped"}


@pytest.mark.asyncio
async def test_vm_cannot_be_marked_running_without_real_provider(tmp_path):
    db = Database(str(tmp_path / "computer.db"))
    service = ComputerAIService(db=db, vm_provider=None)
    user = service.register_user("owner", "owner@example.test", "a-long-password")
    vm = service.create_vm(user["user_id"], "test desktop")
    with pytest.raises(ProviderNotConfigured):
        await service.start_vm(user["user_id"], vm["vm_id"])
    assert service.get_vm(user["user_id"], vm["vm_id"])["status"] == "stopped"


@pytest.mark.asyncio
async def test_vm_lifecycle_uses_provider_and_enforces_ownership(tmp_path):
    db = Database(str(tmp_path / "computer.db"))
    provider = FakeVMProvider()
    service = ComputerAIService(db=db, vm_provider=provider)
    owner = service.register_user("owner", "owner@example.test", "a-long-password")
    other = service.register_user("other", "other@example.test", "another-long-password")
    vm = service.create_vm(owner["user_id"], "desktop")
    with pytest.raises(AccessDenied):
        service.get_vm(other["user_id"], vm["vm_id"])
    started = await service.start_vm(owner["user_id"], vm["vm_id"])
    assert started["status"] == "running"
    stopped = await service.stop_vm(owner["user_id"], vm["vm_id"])
    assert stopped["status"] == "stopped"


def test_users_and_vms_survive_database_reopen(tmp_path):
    path = str(tmp_path / "computer.db")
    first = Database(path)
    service = ComputerAIService(db=first)
    user = service.register_user("persist", "persist@example.test", "long-password-123")
    vm = service.create_vm(user["user_id"], "persistent desktop")
    second = Database(path)
    restored = ComputerAIService(db=second)
    assert restored.get_vm(user["user_id"], vm["vm_id"])["name"] == "persistent desktop"
