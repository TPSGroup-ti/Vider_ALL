import os
import unittest
from unittest.mock import patch

from brilla_ai_agent.motion_worker import process_once


class Response:
    def __init__(self, payload=None, text="", error=None):
        self._payload = payload
        self.text = text
        self.error = error

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload

    def raise_for_status(self):
        if self.error:
            raise RuntimeError(self.error)


class FakeSession:
    def __init__(self, action=None):
        self.action = action
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("get", url, kwargs))
        return Response({"action": self.action})

    def post(self, url, **kwargs):
        self.calls.append(("post", url, kwargs))
        if url == "https://tool.example/run":
            return Response({"ok": True, "changed": False}, text='{"ok":true}')
        return Response({"ok": True})


class MotionWorkerTests(unittest.TestCase):
    @patch.dict(os.environ, {"BRILLA_API_URL": "https://brilla.example", "AGENT_API_KEY": "test-key"})
    def test_idle_queue_does_not_call_any_tool(self):
        session = FakeSession()
        self.assertFalse(process_once(session))
        self.assertEqual([call[0] for call in session.calls], ["get"])

    @patch.dict(os.environ, {"BRILLA_API_URL": "https://brilla.example", "AGENT_API_KEY": "test-key"})
    def test_approved_action_calls_assigned_tool_and_reports_result(self):
        action = {
            "action_id": "mact_1", "agent_id": "mot_1", "agent_name": "Researcher",
            "agent_purpose": "Fetch public information", "goal": "Check public status",
            "proposal": "Call the approved status endpoint", "tool_url": "https://tool.example/run",
        }
        session = FakeSession(action)
        self.assertTrue(process_once(session))
        self.assertEqual([call[0] for call in session.calls], ["get", "post", "post"])
        tool_call = session.calls[1]
        self.assertEqual(tool_call[1], "https://tool.example/run")
        self.assertEqual(tool_call[2]["json"]["action_id"], "mact_1")
        result_call = session.calls[2]
        self.assertTrue(result_call[1].endswith("/agent/motion/actions/mact_1/result"))
        self.assertEqual(result_call[2]["json"]["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
