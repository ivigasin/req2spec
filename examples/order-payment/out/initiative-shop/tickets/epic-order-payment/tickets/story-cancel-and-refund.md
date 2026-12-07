---
id: 2
type: story
title: "Customers cancel orders and get refunds"
parent: epic-order-payment
after: [1]
refined: false
hitl: false
risk: medium
---

<!-- No covers, invariants or context here: BMAD keeps the [[entry]] lists of tickets.toml. -->

# Customers cancel orders and get refunds

## Description

A customer cancels an open order, or a paid one and is refunded the charge with a receipt by email.

## Verification

- Verify: Cancel an open order, cancel a paid order: both cancelled, the paid one refunded once and a receipt sent.
