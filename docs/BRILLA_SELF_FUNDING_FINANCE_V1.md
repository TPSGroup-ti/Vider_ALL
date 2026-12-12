# BRILLA Self-Funding Finance v1

This module is the first finance-control foundation for a future self-funding Brilla service.

## Included
- Persistent SQLite income and expense ledger.
- Integer minor-unit money representation (for example, cents or satang).
- Idempotent income references to reduce duplicate bookkeeping.
- Explicit vendor allow-list checks.
- Cash-balance, per-transaction, and monthly operational spend limits.
- A separate target monthly budget, displayed for planning only and never treated as available credit or spend authority.
- Expense reservations recorded as `authorized_pending_payment`.

## Important limits
- This module records income and authorizes/reserves proposed expenses; it does **not** initiate bank transfers, card charges, subscriptions, refunds, withdrawals, or payments.
- It does not create revenue. Revenue must come from real, lawful products/services with customer consent, accurate disclosures, and valid invoices.
- No bank, card, payment processor, tax, identity-verification, or merchant account is connected in v1.
- The vendor allow-list must be configured by the account owner through an authenticated administrative process. Do not accept a caller-provided boolean as proof of owner authorization in a public API.
- Income must be reconciled against trusted payment-provider settlement records before being treated as available cash. The basic ledger API is not proof that funds have settled.
- Legal entity and beneficial-owner details must be entered and verified by the actual owner through each provider's official onboarding flow. Do not embed identity numbers, home addresses, or phone numbers in source code, prompts, logs, or public repository files.
- Brilla must not impersonate a person, misrepresent company status, bypass KYC/AML, or sign contracts without legally valid authority.

## Required before live use
1. Add a persistent, transaction-safe monthly budget ledger shared across workers.
2. Integrate a payment processor using its official API and verified webhooks.
3. Reconcile settled revenue, refunds, chargebacks, taxes, and provider fees.
4. Store credentials only in a secret manager with least privilege and rotation.
5. Add owner-configured spending caps, vendor approvals, alerts, and an emergency stop.
6. Have the owner complete provider KYC and authorize any mandate or payment instrument directly.
7. Test in a sandbox environment before any live money movement.

## API sketch

```python
from brilla_ai_agent.omnia.finance import FinanceLedger

ledger = FinanceLedger(
    "/app/data/finance.db",
    monthly_spend_limit=5000,       # enforceable funded cap, in minor currency units
    per_transaction_limit=2000,
    target_monthly_budget_minor=100_000_000_000,  # USD 1B target expressed in cents
    authorized_vendors={"approved-cloud-vendor"},
)
```

The current implementation is a bookkeeping and policy component only. The target budget is a planning target, not a credit facility, cash balance, payment mandate, or authorization to spend. `monthly_spend_limit` is the operational ceiling and must be set no higher than verified available funding and the owner's separately confirmed provider limits. Do not interpret `authorized_for_payment` as a completed payment or as a bank/payment-provider authorization.
