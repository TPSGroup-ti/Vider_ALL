import tempfile
import unittest
from pathlib import Path

from brilla_ai_agent.omnia.finance import FinanceLedger, FinancePolicyError


class FinanceLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = FinanceLedger(
            str(Path(self.tmp.name) / "finance.db"),
            monthly_spend_limit=5000,
            per_transaction_limit=2000,
            authorized_vendors={"Cloud Provider", "Cloud", "API Provider"},
        )

    def tearDown(self):
        self.ledger.close()
        self.tmp.cleanup()

    def test_records_income_and_expense_in_minor_units(self):
        self.ledger.record_income(amount_minor=10000, source="approved_service_sale", reference="inv-1")
        result = self.ledger.authorize_expense(
            amount_minor=1500, category="cloud", vendor="Cloud Provider",
            reference="bill-1", owner_authorized_vendor=True,
        )
        self.assertEqual(result["decision"], "authorized_for_payment")
        self.assertEqual(result["available_balance_minor"], 8500)

    def test_rejects_expense_when_cash_balance_is_insufficient(self):
        with self.assertRaises(FinancePolicyError):
            self.ledger.authorize_expense(
                amount_minor=1000, category="api", vendor="API Provider",
                reference="bill-2", owner_authorized_vendor=True,
            )

    def test_requires_owner_authorized_vendor_and_valid_invoice(self):
        self.ledger.record_income(amount_minor=5000, source="service_sale", reference="inv-3")
        with self.assertRaises(FinancePolicyError):
            self.ledger.authorize_expense(
                amount_minor=1000, category="cloud", vendor="Unknown Vendor",
                reference="bill-3", owner_authorized_vendor=False,
            )

    def test_enforces_per_transaction_and_monthly_limits(self):
        self.ledger.record_income(amount_minor=10000, source="service_sale", reference="inv-4")
        with self.assertRaises(FinancePolicyError):
            self.ledger.authorize_expense(
                amount_minor=2500, category="cloud", vendor="Cloud",
                reference="bill-4", owner_authorized_vendor=True,
            )
        self.ledger.authorize_expense(
            amount_minor=2000, category="cloud", vendor="Cloud",
            reference="bill-5", owner_authorized_vendor=True,
        )
        self.ledger.authorize_expense(
            amount_minor=2000, category="cloud", vendor="Cloud",
            reference="bill-6", owner_authorized_vendor=True,
        )
        with self.assertRaises(FinancePolicyError):
            self.ledger.authorize_expense(
                amount_minor=2000, category="cloud", vendor="Cloud",
                reference="bill-8", owner_authorized_vendor=True,
            )

    def test_idempotency_prevents_duplicate_income(self):
        first = self.ledger.record_income(amount_minor=1000, source="service_sale", reference="inv-7")
        second = self.ledger.record_income(amount_minor=1000, source="service_sale", reference="inv-7")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(self.ledger.balance()["income_minor"], 1000)

    def test_target_budget_is_separate_from_enforceable_monthly_spend_limit(self):
        target = 100_000_000_000  # USD 1B expressed in cents
        self.ledger.close()
        self.ledger = FinanceLedger(
            str(Path(self.tmp.name) / "finance-target.db"),
            monthly_spend_limit=5000,
            per_transaction_limit=2000,
            target_monthly_budget_minor=target,
            authorized_vendors={"Cloud"},
        )
        self.assertEqual(self.ledger.balance()["target_monthly_budget_minor"], target)
        self.assertEqual(self.ledger.balance()["monthly_limit_minor"], 5000)
        self.ledger.record_income(amount_minor=10000, source="settled_revenue", reference="target-income")
        with self.assertRaises(FinancePolicyError):
            self.ledger.authorize_expense(
                amount_minor=6000, category="cloud", vendor="Cloud",
                reference="over-operational-cap", owner_authorized_vendor=True,
            )

    def test_target_budget_cannot_be_lower_than_operational_limit(self):
        with self.assertRaises(FinancePolicyError):
            FinanceLedger(
                str(Path(self.tmp.name) / "invalid-target.db"),
                monthly_spend_limit=5000,
                per_transaction_limit=2000,
                target_monthly_budget_minor=4999,
            )

    def test_invalid_money_amounts_are_rejected(self):
        for amount in (0, -1, True, 1.5):
            with self.subTest(amount=amount):
                with self.assertRaises(FinancePolicyError):
                    self.ledger.record_income(amount_minor=amount, source="sale", reference="bad")


if __name__ == "__main__":
    unittest.main()
