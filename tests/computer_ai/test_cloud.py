import pytest

from computer_ai.database import Database
from computer_ai.services import ComputerAIService, ProviderNotConfigured


@pytest.mark.asyncio
async def test_sync_does_not_claim_success_without_cloud_provider(tmp_path):
    service = ComputerAIService(db=Database(str(tmp_path / "computer.db")))
    user = service.register_user("cloud", "cloud@example.test", "long-password-123")
    with pytest.raises(ProviderNotConfigured):
        await service.sync_cloud(user["user_id"])
