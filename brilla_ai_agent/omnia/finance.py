from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any


class FinancePolicyError(ValueError):
    """Raised when a proposed ledger entry violates the finance policy."""


class FinanceLedger:
    """Persistent bookkeeping and spend authorization; never moves money itself."""

    def __init__(
        self,
        db_path: str,
        *,
        monthly_spend_limit: int,
        per_transaction_limit: int,
        target_monthly_budget_minor: int | None = None,
        authorized_vendors: set[str] | None = None,
    ) -> None:
        self._validate_amount(monthly_spend_limit)
        self._validate_amount(per_transaction_limit)
        target = monthly_spend_limit if target_monthly_budget_minor is None else target_monthly_budget_minor
        self._validate_amount(target)
        if per_transaction_limit > monthly_spend_limit:
            raise FinancePolicyError("Per-transaction limit cannot exceed monthly limit")
        if monthly_spend_limit > target:
            raise FinancePolicyError("Operational monthly limit cannot exceed the target budget")
        self.monthly_spend_limit = monthly_spend_limit
        self.target_monthly_budget_minor = target
        self.per_transaction_limit = per_transaction_limit
        self.authorized_vendors = {v.strip().casefold() for v in (authorized_vendors or set()) if v.strip()}
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS finance_entries (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
                category TEXT NOT NULL,
                counterparty TEXT NOT NULL,
                reference TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        self._conn.commit()

    @staticmethod
    def _validate_amount(amount: Any) -> None:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise FinancePolicyError("Money must be a positive integer in the currency's minor unit")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _month_prefix() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    def _sum(self, kind: str, *, month_only: bool = False) -> int:
        query = "SELECT COALESCE(SUM(amount_minor), 0) FROM finance_entries WHERE kind=?"
        args: list[Any] = [kind]
        if month_only:
            query += " AND substr(created_at, 1, 7)=?"
            args.append(self._month_prefix())
        return int(self._conn.execute(query, args).fetchone()[0])

    def record_income(self, *, amount_minor: int, source: str, reference: str) -> dict:
        self._validate_amount(amount_minor)
        source = source.strip()
        reference = reference.strip()
        if not source or not reference:
            raise FinancePolicyError("Income source and unique reference are required")
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM finance_entries WHERE reference=?", (reference,)
            ).fetchone()
            if existing:
                if existing["kind"] != "income" or existing["amount_minor"] != amount_minor:
                    raise FinancePolicyError("Reference already exists with different transaction data")
                return dict(existing)
            entry = {
                "id": "fin_" + uuid.uuid4().hex,
                "kind": "income",
                "amount_minor": amount_minor,
                "category": "revenue",
                "counterparty": source,
                "reference": reference,
                "status": "recorded",
                "created_at": self._now(),
            }
            self._conn.execute(
                "INSERT INTO finance_entries VALUES(?,?,?,?,?,?,?,?)",
                tuple(entry.values()),
            )
            self._conn.commit()
            return entry

    def authorize_expense(
        self,
        *,
        amount_minor: int,
        category: str,
        vendor: str,
        reference: str,
        owner_authorized_vendor: bool = False,
    ) -> dict:
        self._validate_amount(amount_minor)
        category, vendor, reference = category.strip(), vendor.strip(), reference.strip()
        if not category or not vendor or not reference:
            raise FinancePolicyError("Expense category, vendor, and unique invoice reference are required")
        if not owner_authorized_vendor or vendor.casefold() not in self.authorized_vendors:
            raise FinancePolicyError("Vendor must be explicitly allow-listed by the account owner")
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM finance_entries WHERE reference=?", (reference,)
            ).fetchone()
            if existing:
                if existing["kind"] == "expense" and existing["amount_minor"] == amount_minor:
                    return {
                        "id": existing["id"], "decision": "authorized_for_payment",
                        "amount_minor": amount_minor, "available_balance_minor": self.balance()["available_minor"],
                        "status": existing["status"],
                    }
                raise FinancePolicyError("Reference already exists with different transaction data")
            if amount_minor > self.per_transaction_limit:
                raise FinancePolicyError("Expense exceeds the per-transaction limit")
            monthly_spend = self._sum("expense", month_only=True)
            if monthly_spend + amount_minor > self.monthly_spend_limit:
                raise FinancePolicyError("Expense exceeds the monthly spend limit")
            available = self._sum("income") - self._sum("expense")
            if amount_minor > available:
                raise FinancePolicyError("Insufficient recorded cash balance")
            entry = {
                "id": "fin_" + uuid.uuid4().hex,
                "kind": "expense",
                "amount_minor": amount_minor,
                "category": category,
                "counterparty": vendor,
                "reference": reference,
                "status": "authorized_pending_payment",
                "created_at": self._now(),
            }
            self._conn.execute(
                "INSERT INTO finance_entries VALUES(?,?,?,?,?,?,?,?)",
                tuple(entry.values()),
            )
            self._conn.commit()
            return {
                "id": entry["id"], "decision": "authorized_for_payment",
                "amount_minor": amount_minor,
                "available_balance_minor": available - amount_minor,
                "status": entry["status"],
            }

    def balance(self) -> dict[str, int]:
        with self._lock:
            income = self._sum("income")
            expenses = self._sum("expense")
            return {
                "income_minor": income,
                "reserved_expenses_minor": expenses,
                "available_minor": income - expenses,
                "monthly_spend_minor": self._sum("expense", month_only=True),
                "monthly_limit_minor": self.monthly_spend_limit,
                "target_monthly_budget_minor": self.target_monthly_budget_minor,
            }

    def entries(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM finance_entries ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
            return [dict(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
