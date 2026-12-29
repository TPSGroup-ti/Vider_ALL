import sqlite3
import unittest

from brilla_ai_agent.motion_runtime import (
    approve_action,
    claim_next_action,
    complete_action,
    create_agent,
    initialize_motion_tables,
    plan_cycle,
)


class MotionRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_motion_tables(self.conn)
        self.agent = create_agent(self.conn, "Planner", "Plan bounded work", "2026-12-29T00:00:00+00:00")
        from brilla_ai_agent.motion_runtime import set_agent_goal
        set_agent_goal(self.conn, self.agent["id"], "Deliver a reviewed next step", "2026-12-29T00:00:00+00:00")

    def tearDown(self):
        self.conn.close()

    def test_agent_is_persisted_and_starts_stopped(self):
        row = self.conn.execute("SELECT * FROM motion_agents WHERE id=?", (self.agent["id"],)).fetchone()
        self.assertEqual(row["name"], "Planner")
        self.assertEqual(row["status"], "stopped")

    def test_cycle_creates_proposal_without_executing_it(self):
        plan = plan_cycle(self.conn, self.agent["id"], "2026-12-29T00:00:01+00:00")
        self.assertEqual(plan["status"], "proposed")
        row = self.conn.execute("SELECT status FROM motion_actions WHERE id=?", (plan["action_id"],)).fetchone()
        self.assertEqual(row["status"], "proposed")

    def test_action_requires_approval_before_worker_claim(self):
        plan = plan_cycle(self.conn, self.agent["id"], "2026-12-29T00:00:01+00:00")
        with self.assertRaises(ValueError):
            claim_next_action(self.conn, "2026-12-29T00:00:02+00:00")
        approved = approve_action(self.conn, plan["action_id"], "2026-12-29T00:00:03+00:00")
        self.assertEqual(approved["status"], "queued")
        claimed = claim_next_action(self.conn, "2026-12-29T00:00:04+00:00")
        self.assertEqual(claimed["action_id"], plan["action_id"])
        self.assertEqual(claimed["status"], "running")

    def test_action_result_must_follow_worker_claim(self):
        plan = plan_cycle(self.conn, self.agent["id"], "2026-12-29T00:00:01+00:00")
        with self.assertRaises(ValueError):
            complete_action(self.conn, plan["action_id"], "succeeded", "ok", "", "2026-12-29T00:00:02+00:00")


if __name__ == "__main__":
    unittest.main()
