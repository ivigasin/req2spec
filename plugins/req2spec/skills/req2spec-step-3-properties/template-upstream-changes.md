# Upstream changes: epic-order-payment

These properties come only from architect assumptions, so no BMAD id declares them yet. Add each
item to the PRD's `## Invariants` section through John (`bmad-agent-pm`) or Sofia (`bmad-agent-po`),
with the id and the wording below. Then roll req2spec back to step 0.

- **INV-4 — Reconciled within an hour:** When the payment provider has taken the money and the order is still open, the system shall mark the order paid within one hour. (from A-003)
