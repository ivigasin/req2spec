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

<!-- No covers, invariants or context here: tickets.py keeps the entry's lists (load_folder, lines 407-412). -->

# Customers cancel orders and get refunds

## Description

A declined charge keeps the order open; a customer cancels an open order, or a paid one and is refunded.

## Verification

- Verify: Decline a charge, cancel an open order, cancel a paid order: open, cancelled, refunded.
