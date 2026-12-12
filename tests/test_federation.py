import tempfile
import unittest
from pathlib import Path

from brilla_ai_agent.omnia.federation import FederationPermissionError, FederationRegistry


class FederationRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = FederationRegistry(str(Path(self.tmp.name) / "federation.db"), creator_id="owner")

    def tearDown(self):
        self.tmp.cleanup()

    def register_peer(self):
        return self.registry.register(
            actor="owner", name="Research AI", endpoint="https://peer.example/api",
            capabilities=["research", "summarize"], consent_version="brilla-federation-v1",
        )

    def test_registration_requires_creator_and_explicit_consent(self):
        with self.assertRaises(FederationPermissionError):
            self.registry.register(actor="stranger", name="Peer", endpoint="https://peer.example",
                                   capabilities=["research"], consent_version="v1")
        with self.assertRaises(ValueError):
            self.registry.register(actor="owner", name="Peer", endpoint="https://peer.example",
                                   capabilities=["research"], consent_version="")
        self.assertEqual(self.registry.discover(), [])

    def test_registered_peer_is_discoverable_and_secret_is_not_returned_again(self):
        created = self.register_peer()
        self.assertTrue(created["token"])
        self.assertNotIn("token_hash", created["node"])
        self.assertEqual(self.registry.discover("research")[0]["id"], created["node"]["id"])
        self.assertEqual(self.registry.authenticate_node(created["token"])["id"], created["node"]["id"])

    def test_peer_can_revoke_itself_and_token_stops_working(self):
        created = self.register_peer()
        node_id = created["node"]["id"]
        self.registry.revoke(actor=node_id, node_id=node_id)
        self.assertEqual(self.registry.get_node(node_id)["status"], "revoked")
        with self.assertRaises(FederationPermissionError):
            self.registry.authenticate_node(created["token"])

    def test_creator_kill_switch_hides_all_peers_and_can_resume(self):
        created = self.register_peer()
        self.registry.set_enabled(actor="owner", enabled=False)
        self.assertEqual(self.registry.discover(), [])
        self.assertFalse(self.registry.status()["enabled"])
        self.registry.set_enabled(actor="owner", enabled=True)
        self.assertEqual(len(self.registry.discover()), 1)

    def test_private_or_non_https_peer_endpoints_are_rejected(self):
        for endpoint in ("http://peer.example", "https://localhost/api", "https://user:pass@peer.example"):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    self.registry.register(actor="owner", name="Peer", endpoint=endpoint,
                                            capabilities=["research"], consent_version="v1")


if __name__ == "__main__":
    unittest.main()
