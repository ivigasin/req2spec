---
type: initiative
title: "Customers buy from the shop"
okrs: [OKR-1]
sources: [out/initiative-shop/prd-shop/prd-shop.md]
companions: []
after: []
risk: medium
---

<!-- Container contract: hold only the reconciled contract — Outcome, OKRs, verbatim Capabilities (`INIT-01..`, `CAP-N`, `E01..`), EARS Invariants, `Done when`, Boundaries, typed `References`, and `Notes`. -->

# Customers buy from the shop

## Description

Customers place, pay for and cancel orders in the shop.

## Outcome

Customers pay for orders without being charged twice.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Children |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-1 | Median charge duration | 4 s | 3 s | 2 s | 1 s | Telemetry, weekly | E01 |

## Capabilities

| ID | Capability / Workstream | Owning Children | OKRs Moved |
| --- | --- | --- | --- |
| CAP-1 | Order payment | E01 | OKR-1 |

## Invariants

- **INV-1 — Charge once:** Each order shall be charged at most once.
- **INV-2 — No charge after cancel:** IF an order is cancelled, THEN the payment service shall not charge the order.

## Done when

- OKR-1 reaches Good and INV-1 holds in production.

## References

- prd — out/initiative-shop/prd-shop/prd-shop.md, section Invariants
