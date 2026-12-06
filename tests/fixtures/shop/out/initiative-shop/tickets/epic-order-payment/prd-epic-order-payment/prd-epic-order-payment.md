---
title: "Order payment"
template: prd-epic
label: "Epic PRD"
version: 1.2.0
status: draft
created: "2026-12-01"
updated: "2026-12-01"
---

<!-- purpose: Everything needed to build one capability and prove it worked, detailed enough that stories can be cut from it with nothing dropped. -->

# Order payment

## Table of Contents

## Context

Parent: [Shop](../../../prd-shop/prd-shop.md). Customers pay for and cancel orders. Owns CAP-1; moves OKR-1 to Good. Binding invariants: Charge once (INV-1), No charge after cancel (INV-2).

## Journeys and flows

- E01-UJ-1: Dana opens her order, pays (E01-REQ-01), and sees it paid; she presses Pay again and is refused (E01-REQ-02).

## Requirements
<!-- Numbered atomic EARS clauses with a short bold handle (`- **E02-REQ-01 — <short handle>:** <EARS clause>`, or `REQ-01` standalone). -->

- **E01-REQ-01 — Pay:** WHEN a customer submits payment for an open order, the payment service shall charge the order total.
- **E01-REQ-02 — Repeated pay:** IF a customer submits payment for a paid order, THEN the payment service shall reject the payment.
- **E01-REQ-03 — Declined charge:** IF the payment provider declines a charge, THEN the order service shall keep the order open.
  - SHA-256 is used for the provider reference; this sub-bullet declares nothing.

| ID | Clause |
| --- | --- |
| E01-REQ-04 | Cancel: WHEN a customer cancels an open order, the order service shall mark the order cancelled. |

- **E01-REQ-05 — Refund:** WHEN a customer cancels a paid order, the payment service shall refund the order total.
- **E01-REQ-06 (OKR-1) — Charge telemetry:** WHEN a charge finishes, the telemetry service shall record the charge duration.

A clause in the wrong shape, kept as an example only:

```markdown
- **E01-REQ-99 — Example:** The system shall be fast.
```

## Rules, edge cases and failure modes

| Case | What the product does |
| --- | --- |
| Pay pressed twice | The second payment is rejected (E01-REQ-02). |

## Changes to the parent

None.

## Open questions

- E01-OQ-1: Which payment provider? Owner: architect.
