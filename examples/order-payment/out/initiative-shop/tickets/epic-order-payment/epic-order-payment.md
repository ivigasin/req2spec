---
type: epic
title: "Customers pay for and cancel orders"
parent: initiative-shop
covers: [CAP-1]
okrs: [OKR-1]
invariants: [INV-1, INV-2]
sources: [out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md]
companions: []
after: []
refined: true
risk: medium
---

<!-- Refined epic: adds verbatim EARS `Requirements` and `Story Coverage Matrix`. -->

# Customers pay for and cancel orders

## Description

A customer pays for an open order once, never more than its total, and can cancel it; a paid order that is cancelled is refunded.

## Outcome

Customers are charged exactly the order total, once, and get their money back when they cancel.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-1 | Median charge duration | 4 s | 3 s | 2 s | 1 s | Telemetry, weekly | S1 |

## Invariants

<!-- Binary rules in EARS Ubiquitous or Unwanted syntax (`INV-N` preserved verbatim). -->

- **INV-1 — Charge once:** Each order shall be charged at most once.
- **INV-2 — No overcharge:** The payment service shall never charge an order more than the order total.

## Requirements

<!-- Preserve `E0X-REQ-xx` or standalone `REQ-NN` IDs verbatim. -->

- **E01-REQ-01 — Pay:** WHEN a customer submits payment for an open order, the payment service shall charge the order total.
- **E01-REQ-02 — Repeated pay:** IF a customer submits payment for a paid order, THEN the payment service shall reject the payment.
- **E01-REQ-03 — Declined charge:** IF the payment provider declines a charge, THEN the order service shall keep the order open and shall record no charge for the order.
- **E01-REQ-04 — Cancel:** WHEN a customer cancels an open or paid order, the order service shall mark the order cancelled and the payment service shall refund any charge taken for it.
- **E01-REQ-05 — Refund receipt:** WHEN the payment service refunds an order, the notification service shall send the customer a refund receipt.
- **E01-REQ-06 (OKR-1) — Charge telemetry:** WHEN a charge finishes, the telemetry service shall record the charge duration.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** | Pay for an order once | E01-REQ-01, E01-REQ-02, E01-REQ-03, E01-REQ-06 | INV-1, INV-2 | OKR-1 |
| **S2** | Cancel orders and get refunds | E01-REQ-04, E01-REQ-05 | — | — |

## Done when

- OKR-1 reaches Good and INV-1 holds for every order.

## Boundaries

- Non-goal: partial refunds.

## References

- prd — out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md, section Requirements
