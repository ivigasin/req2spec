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

Parent: [Shop](../../../prd-shop/prd-shop.md). Customers pay for and cancel orders. Owns CAP-1; moves OKR-1 to Good. Binding invariants: Charge once (INV-1), No overcharge (INV-2).

## Journeys and flows

- E01-UJ-1: Dana opens her order, pays (E01-REQ-01), and sees it paid; she presses Pay again and is refused (E01-REQ-02).
- E01-UJ-2: Dana's card is declined; her order stays open and she pays again with another card (E01-REQ-03).
- E01-UJ-3: Dana cancels a paid order, gets the total back and a receipt by email (E01-REQ-04, E01-REQ-05).

## Requirements
<!-- Numbered atomic EARS clauses with a short bold handle (`- **E02-REQ-01 — <short handle>:** <EARS clause>`, or `REQ-01` standalone). -->

- **E01-REQ-01 — Pay:** WHEN a customer submits payment for an open order, the payment service shall charge the order total.
- **E01-REQ-02 — Repeated pay:** IF a customer submits payment for a paid order, THEN the payment service shall reject the payment.
- **E01-REQ-03 — Declined charge:** IF the payment provider declines a charge, THEN the order service shall keep the order open and shall record no charge for the order.
- **E01-REQ-04 — Cancel:** WHEN a customer cancels an open or paid order, the order service shall mark the order cancelled and the payment service shall refund any charge taken for it.
- **E01-REQ-05 — Refund receipt:** WHEN the payment service refunds an order, the notification service shall send the customer a refund receipt.
- **E01-REQ-06 (OKR-1) — Charge telemetry:** WHEN a charge finishes, the telemetry service shall record the charge duration.

## Rules, edge cases and failure modes

| Case | What the product does |
| --- | --- |
| Pay pressed twice | The second payment is rejected (E01-REQ-02). |
| Card declined | The order stays open and can be paid again (E01-REQ-03). |
| Paid order cancelled | The charge is refunded and the customer gets a receipt (E01-REQ-04, E01-REQ-05). |

## Changes to the parent

None.

## Open questions

- E01-OQ-1: Which payment provider? Owner: architect.
