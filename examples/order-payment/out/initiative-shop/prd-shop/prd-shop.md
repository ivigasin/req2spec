---
title: "Shop"
template: prd
label: "Initiative PRD"
version: 1.5.0
forbid_id_prefixes: [FR, REQ]
status: draft
created: "2026-12-01"
updated: "2026-12-01"
---

<!-- purpose: The contract several epics build under: what the work is for, how success is graded, what none of them may break, and how it splits. -->

# Shop

## Table of Contents

## Problem and users

Customers who buy from the shop are sometimes charged twice for one order, and refunds after a
cancellation depend on a support ticket. Dana, a returning customer, wants to pay once, see her
order paid, and get her money back without asking when she cancels.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Epics |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-1 | Median charge duration | 4 s | 3 s | 2 s | 1 s | Telemetry, weekly | E01 |

## Scope and non-goals

- In now: paying for and cancelling orders.
- Never: a loyalty programme.

## Invariants
<!-- Binary pass or fail rules inherited by every epic, written in EARS Ubiquitous or Unwanted syntax: `- **INV-N — <short handle>:** <Subject> shall <rule>.` -->

- **INV-1 — Charge once:** Each order shall be charged at most once.
- **INV-2 — No overcharge:** The payment service shall never charge an order more than the order total.
- **INV-3 — Audit trail:** The order service shall record every order state change.

## Shared nouns and seams

| Noun | What it is | Major states | System of record |
| --- | --- | --- | --- |
| Order | A customer's purchase, with its total | open, paid, cancelled | Order service |
| Charge | Money taken for an order through the payment provider | settled, declined, refunded | Payment service |

## Journeys

- UJ-1: Dana pays for her order and gets a receipt (E01).

## Capabilities Matrix

| ID | Capability | Owning Epics | OKRs Moved |
| --- | --- | --- | --- |
| CAP-1 | Order payment | E01 | OKR-1 |

## Epic map

### E01: Order payment

CAP-1. Customers pay for and cancel orders. Done when a paid order cannot be charged again. Moves OKR-1.

## Deferred decisions and risks

| ID | Question | Owner | Needed by |
| --- | --- | --- | --- |
| OQ-1 | Which payment provider? | Architect | E01 start |
