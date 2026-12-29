import os
import unittest

os.environ["AGENT_API_KEY"] = "agent-test-key"
os.environ["AGENT_DB_PATH"] = ":memory:"
os.environ["OMNIA_API_KEY"] = "omnia-test-key"
os.environ["OMNIA_CREATOR_ID"] = "creator-test"
os.environ["OMNIA_DB_PATH"] = ":memory:"
os.environ["OMNIA_ALLOWED_HOSTS"] = "ai.example.com"
os.environ["OMNIA_MCP_ALLOWED_HOSTS"] = "mcp.example.com"

from brilla_ai_agent.main import app as brilla_app


class IntegratedBrillaTests(unittest.TestCase):
    def test_omnia_is_mounted_inside_existing_brilla_app(self):
        mount = next((route for route in brilla_app.routes
                      if getattr(route, "path", None) == "/omnia"), None)
        self.assertIsNotNone(mount)
        child_paths = {route.path for route in mount.app.routes}
        self.assertIn("/providers", child_paths)
        self.assertIn("/knowledge/documents/embed", child_paths)
        self.assertIn("/agents/requests/{run_id}/approve", child_paths)

    def test_existing_agent_routes_remain_registered(self):
        paths = {getattr(route, "path", None) for route in brilla_app.routes}
        self.assertIn("/agent/think", paths)
        self.assertIn("/agent/execute", paths)
        self.assertIn("/agent/tasks/{task_id}/approve", paths)
        self.assertIn("/agent/coding/jobs", paths)
        self.assertIn("/agent/coding/jobs/next", paths)
        self.assertIn("/agent/coding/jobs/{job_id}/result", paths)
        self.assertIn("/agent/coding/jobs/{job_id}", paths)


    def test_local_coding_job_queue_lifecycle(self):
        import tempfile
        from pathlib import Path
        from brilla_ai_agent import main as main_module

        previous_path = main_module.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            main_module.DB_PATH = str(Path(temp_dir) / "agent.db")
            try:
                main_module.initialize()
                queued = main_module.create_coding_job(
                    main_module.CodingJobInput(prompt="Add a safe unit test")
                )
                self.assertEqual(queued["status"], "queued")
                claimed = main_module.claim_coding_job()
                self.assertEqual(claimed["job"]["job_id"], queued["job_id"])
                self.assertEqual(main_module.claim_coding_job()["job"], None)
                completed = main_module.finish_coding_job(
                    queued["job_id"],
                    main_module.CodingJobResultInput(
                        status="succeeded", result="Tests added"
                    ),
                )
                self.assertEqual(completed["status"], "succeeded")
                stored = main_module.get_coding_job(queued["job_id"])
                self.assertEqual(stored["job"]["result"], "Tests added")
            finally:
                main_module.DB_PATH = previous_path

    def test_tool_task_requires_owner_approval_before_worker_execution(self):
        import json
        import tempfile
        from pathlib import Path
        from brilla_ai_agent import main as main_module

        previous_path = main_module.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            main_module.DB_PATH = str(Path(temp_dir) / "agent.db")
            try:
                main_module.initialize()
                timestamp = main_module.now()
                with main_module.db() as connection:
                    connection.execute(
                        "INSERT INTO tools VALUES (?,?,?,?,?)",
                        ("tool-approved", "safe-tool", "https://example.com/run", "", timestamp),
                    )
                    connection.execute(
                        "INSERT INTO tasks (id,prompt,tool_id,status,payload,created_at,updated_at) "
                        "VALUES (?,?,?,?,?,?,?)",
                        ("task-approved", "run approved work", "tool-approved", "planned", "{}", timestamp, timestamp),
                    )
                result = main_module.approve_task(
                    "task-approved", main_module.ApproveTaskInput(payload={"mode": "safe"})
                )
                self.assertEqual(result["status"], "approved")
                with main_module.db() as connection:
                    row = connection.execute(
                        "SELECT status,payload FROM tasks WHERE id=?", ("task-approved",)
                    ).fetchone()
                self.assertEqual(row["status"], "approved")
                self.assertEqual(json.loads(row["payload"]), {"mode": "safe"})
            finally:
                main_module.DB_PATH = previous_path

    def test_runtime_status_reports_worker_heartbeat_and_task_queue(self):
        import tempfile
        from pathlib import Path
        from brilla_ai_agent import main as main_module
        from brilla_runtime_worker import BrillaRuntimeWorker

        previous_path = main_module.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / "agent.db"
            main_module.DB_PATH = str(database)
            try:
                main_module.initialize()
                self.assertEqual(main_module.runtime_status()["worker_status"], "offline")
                BrillaRuntimeWorker(database_path=database).record_heartbeat()
                status = main_module.runtime_status()
                self.assertEqual(status["worker_status"], "online")
                self.assertEqual(status["workers"][0]["service_id"], "brilla-runtime-worker")
            finally:
                main_module.DB_PATH = previous_path

    def test_self_evolving_routes_are_registered(self):
        paths = {getattr(route, "path", None) for route in brilla_app.routes}
        self.assertIn("/agent/evolution/systems", paths)
        self.assertIn("/agent/evolution/assess", paths)
        self.assertIn("/agent/evolution/proposals", paths)
        self.assertIn("/agent/evolution/proposals/{proposal_id}/approve", paths)
        self.assertIn("/agent/platform/discovery/report", paths)
        self.assertIn("/agent/platform/heartbeat", paths)
        self.assertIn("/agent/platform/status", paths)
        self.assertIn("/agent/runtime/status", paths)
        self.assertIn("/agent/platform/export", paths)

    def test_evolution_proposal_requires_approval_before_coding_job(self):
        import tempfile
        from pathlib import Path
        from brilla_ai_agent import main as main_module

        previous_path = main_module.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            main_module.DB_PATH = str(Path(temp_dir) / "agent.db")
            try:
                main_module.initialize()
                main_module.ensure_evolution_tables()
                proposed = main_module.create_evolution_proposal(
                    main_module.EvolutionProposalInput(
                        name="Workflow Planner",
                        description="Plan and prioritize work",
                        required_capabilities=["plan_workflows"],
                    )
                )["proposal"]
                self.assertEqual(proposed["status"], "proposed")
                with main_module.db() as conn:
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM coding_jobs").fetchone()[0], 0)
                approved = main_module.approve_evolution_proposal(proposed["proposal_id"])
                self.assertEqual(approved["status"], "approved")
                self.assertTrue(approved["coding_job_id"].startswith("code_"))
                with main_module.db() as conn:
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM coding_jobs").fetchone()[0], 1)
            finally:
                main_module.DB_PATH = previous_path

    def test_platform_discovery_heartbeat_and_export_are_persistent(self):
        import tempfile
        from pathlib import Path
        from brilla_ai_agent import main as main_module

        previous_path = main_module.DB_PATH
        with tempfile.TemporaryDirectory() as temp_dir:
            main_module.DB_PATH = str(Path(temp_dir) / "agent.db")
            try:
                main_module.initialize()
                report = main_module.report_platform_discovery(
                    main_module.DiscoveryReportInput(
                        source="test-repo",
                        systems=[{"name": "core", "capabilities": ["agent_runtime"]}],
                        api_routes=["/agent/think"],
                        summary={"python_files": 3},
                    )
                )
                self.assertEqual(report["systems_discovered"], 1)
                main_module.platform_heartbeat(
                    main_module.HeartbeatInput(service_id="api", version="test")
                )
                status = main_module.platform_status()
                self.assertEqual(status["registered_systems"], 1)
                self.assertEqual(status["services"][0]["status"], "online")
                exported = main_module.export_platform_catalog()
                self.assertEqual(exported["format"], "brilla-platform-catalog-v1")
                self.assertEqual(exported["systems"][0]["name"], "core")
            finally:
                main_module.DB_PATH = previous_path

    def test_omnia_provider_registration_requires_explicit_allowlist(self):
        from brilla_ai_agent.omnia.core import OmniaCore
        core = OmniaCore(db_path=":memory:", creator_id="creator-test")
        os.environ.pop("OMNIA_ALLOWED_HOSTS", None)
        with self.assertRaises(ValueError):
            core.register_provider(name="bad", model="m", endpoint="https://ai.example.com/v1",
                                   api_key_env="PROVIDER_KEY", capabilities=["chat"])
        os.environ["OMNIA_ALLOWED_HOSTS"] = "ai.example.com"
        provider = core.register_provider(name="good", model="m", endpoint="https://ai.example.com/v1",
                                          api_key_env="PROVIDER_KEY", capabilities=["chat"])
        self.assertEqual(provider["name"], "good")


if __name__ == "__main__":
    unittest.main()
