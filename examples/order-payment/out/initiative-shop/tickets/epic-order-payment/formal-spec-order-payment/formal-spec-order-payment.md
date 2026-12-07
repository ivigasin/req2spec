---
title: 'Formal specification: epic-order-payment'
template: formal-spec
status: draft
sources:
- out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md
- out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md
- out/initiative-shop/initiative-shop.md
- out/initiative-shop/prd-shop/prd-shop.md
created: '2026-12-06'
updated: '2026-12-06'
---
# Formal specification: epic-order-payment

## 1. Task and scope

This specification covers the order payment epic of the shop: a customer pays for an open order,
the payment provider may decline the charge, and a customer cancels an open or a paid order, a
paid one being refunded.

In scope: the Order lifecycle, the charge and its amount against the order total, declined charges,
cancellation and refunds, across the orders and payments modules of the chosen boundaries.

Out of scope: charge telemetry, the audit trail, who may pay or cancel, and the choice of payment
provider, which other BMAD requirements and the architecture cover.

## 2. Glossary

### Events

- **OrderPaid**: the payment service charged the order total.
- **ChargeDeclined**: the payment provider refused a charge for the order.
- **OrderCancelled**: the order service marked the order cancelled.
- **OrderRefunded**: the payment service paid the order total back to the customer.

### Commands

- **PayOrder**: a customer submits payment for an order.
- **CancelOrder**: a customer cancels an order.

### Entities

- **Order**: a customer's purchase, with its total; open, paid or cancelled.

### Actors

- **Customer**: a person who buys from the shop.
- **PaymentProvider**: the outside service that takes and returns the money.

### Values

- **OrderTotal**: the amount charged for an order, fixed before payment.

### Irreversible actions

- **PayOrder**: a charge cannot be undone, only refunded.

## 3. Modules

### orders

Data items: order.status, order.total, payment.charge, charge.declined

Properties:
- E01-REQ-03.1: A declined charge leaves the order open.
- E01-REQ-03.2: A declined charge records no charge for the order.
- E01-REQ-04: A cancelled order holds no charge; cancelling a paid order refunds it.
- INV-1: An order is charged at most once.
- INV-2: An order is never charged more than its total.

### payments

Data items: payment.refund

Properties:
- none

## 4. State machines

### Order

| From | Command/Event | Guard | To |
|---|---|---|---|
| Open | PayOrder / OrderPaid | the order is Open | Paid |
| Open | PayOrder / ChargeDeclined | the order is Open | Open |
| Open | CancelOrder / OrderCancelled | the order is Open | Cancelled |
| Paid | CancelOrder / OrderCancelled, OrderRefunded | the order is Paid; the charge is refunded | Cancelled |

Forbidden:
- Paid to Paid: a paid order is never charged again
- Cancelled to Paid: a cancelled order is never charged
- Cancelled to Open: a cancelled order is never reopened

## 5. Properties by module

### orders

| Property | Statement | Enforced by | Checks | Source |
|---|---|---|---|---|
| E01-REQ-03.1 | A declined charge leaves the order open. | transition | L1: example-based test: the provider declines the charge of an open order; the order is still open; L2: property-based test: for any sequence of pay attempts with declines at any positions, every declined attempt leaves the order open | E01-REQ-03 |
| E01-REQ-03.2 | A declined charge records no charge for the order. | transition | L1: example-based test: after a declined charge the payment journal holds no charge for the order | E01-REQ-03 |
| E01-REQ-04 | A cancelled order holds no charge; cancelling a paid order refunds it. | transition | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) | E01-REQ-04, E01-REQ-05, A-002, A-008, A-009, A-010 |
| INV-1 | An order is charged at most once. | storage_constraint | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) | INV-1, E01-REQ-01, E01-REQ-02, A-001, A-003, A-004 |
| INV-2 | An order is never charged more than its total. | pre_action_check | L1: example-based test: a 40.00 order is charged 40.00, and a request for 80.00 is refused before the provider is called; L2: property-based test: for any order total from 0.01 to 100000.00 and any requested amount, the provider is called only when the amount is between zero and the total | INV-2, E01-REQ-01, A-005 |

### payments

| Property | Statement | Enforced by | Checks | Source |
|---|---|---|---|---|

## 6. Cross-cutting properties

| Property | Statement | Mechanism | Source |
|---|---|---|---|
| E01-REQ-04 | A cancelled order holds no charge; cancelling a paid order refunds it. | saga | E01-REQ-04, E01-REQ-05, A-002, A-008, A-009, A-010 |

## 7. Architect assumptions

- **A-001**: The customer pressed Pay twice and was charged twice. Is that allowed? — No. The second payment is rejected.
- **A-002**: The customer cancelled while the charge was pending, and the charge then settled. Is that allowed? — No. A pending charge blocks cancelling until it settles.
- **A-003**: Two devices paid for the same order at the same moment and both were charged. Is that allowed? — No. Only one charge per order is ever accepted.
- **A-004**: The provider took the money but the order stayed open after a crash, and the customer paid again. Is that allowed? — No. Reconciliation with the provider marks the order paid within one hour, and never charges it again.
- **A-005**: The order total was 40.00 and the provider was asked for 80.00 because a discount was applied the wrong way. Is that allowed? — No. A charge is never more than the order total.
- **A-006**: Another customer paid for Dana's order. Is that allowed? — Yes. Anyone may pay for an order.
- **A-007**: An order stayed unpaid for a month and was then paid. Is that allowed? — Yes. Open orders have no payment deadline in this epic.
- **A-008**: Support undid a charge without a refund. Is that allowed? — No. Money only goes back as a refund.
- **A-009**: The customer pressed Cancel twice and got two refunds. Is that allowed? — No. The second cancel does nothing.
- **A-010**: Cancel and Pay arrived together; the order ended cancelled and still charged. Is that allowed? — No. A cancelled order holds no charge: it is refunded.
- **A-011**: Another customer cancelled Dana's order. Is that allowed? — No. Only the buyer or support may cancel.

## 8. Required checks

- E01-REQ-03.1: L1: example-based test: the provider declines the charge of an open order; the order is still open
- E01-REQ-03.1: L2: property-based test: for any sequence of pay attempts with declines at any positions, every declined attempt leaves the order open
- E01-REQ-03.2: L1: example-based test: after a declined charge the payment journal holds no charge for the order
- E01-REQ-04: L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total)
- E01-REQ-04: L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero
- E01-REQ-04: L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm)
- INV-1: L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order
- INV-1: L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job
- INV-1: L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als)
- INV-2: L1: example-based test: a 40.00 order is charged 40.00, and a request for 80.00 is refused before the provider is called
- INV-2: L2: property-based test: for any order total from 0.01 to 100000.00 and any requested amount, the provider is called only when the amount is between zero and the total

## 9. Story binding

Stories are bound to these properties by BMAD. Run `req2spec.py trace`; the result is in `story-binding.md` beside this file.

## Appendix A. Traceability

| Source | Property | Module | Check |
|---|---|---|---|
| A-001 | INV-1 | orders | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) |
| A-002 | E01-REQ-04 | orders | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) |
| A-003 | INV-1 | orders | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) |
| A-004 | INV-1 | orders | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) |
| A-005 | INV-2 | orders | L1: example-based test: a 40.00 order is charged 40.00, and a request for 80.00 is refused before the provider is called; L2: property-based test: for any order total from 0.01 to 100000.00 and any requested amount, the provider is called only when the amount is between zero and the total |
| A-006 | — | — | non-property: anyone may pay for an order; there is no restriction to formalize |
| A-007 | — | — | non-property: open orders have no payment deadline in this epic; nothing to formalize |
| A-008 | E01-REQ-04 | orders | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) |
| A-009 | E01-REQ-04 | orders | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) |
| A-010 | E01-REQ-04 | orders | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) |
| A-011 | — | — | non-property: who may cancel is authorization, outside the formal model |
| CAP-1 | — | — | non-property: a capability label; its behaviour is stated by the requirements |
| E01-REQ-01 | INV-1 | orders | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) |
| E01-REQ-01 | INV-2 | orders | L1: example-based test: a 40.00 order is charged 40.00, and a request for 80.00 is refused before the provider is called; L2: property-based test: for any order total from 0.01 to 100000.00 and any requested amount, the provider is called only when the amount is between zero and the total |
| E01-REQ-02 | INV-1 | orders | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) |
| E01-REQ-03 | E01-REQ-03.1 | orders | L1: example-based test: the provider declines the charge of an open order; the order is still open; L2: property-based test: for any sequence of pay attempts with declines at any positions, every declined attempt leaves the order open |
| E01-REQ-03 | E01-REQ-03.2 | orders | L1: example-based test: after a declined charge the payment journal holds no charge for the order |
| E01-REQ-04 | E01-REQ-04 | orders | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) |
| E01-REQ-05 | E01-REQ-04 | orders | L1: example-based test: cancel an open order (cancelled, no refund) and a paid order (cancelled, one refund of the total); L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with charges minus refunds equal to zero; L3: runtime observer over the order and payment journals flags a paid order cancelled more than 15 minutes ago with no OrderRefunded event (the saga's stuck-step alarm) |
| E01-REQ-06 | — | — | non-property: telemetry for OKR-1, not domain behaviour |
| INV-1 | INV-1 | orders | L2: property-based test: for any interleaving of 1 to 20 pay requests on one order from any number of clients, the payment journal holds at most one charge for the order; L3: runtime observer over the payment journal flags any order with a second charge, including charges written by the reconciliation job; L4: Alloy assert INV_1 checked over concurrent pay steps: check INV_1 for 4 but 10 steps (model/order.als) |
| INV-2 | INV-2 | orders | L1: example-based test: a 40.00 order is charged 40.00, and a request for 80.00 is refused before the provider is called; L2: property-based test: for any order total from 0.01 to 100000.00 and any requested amount, the provider is called only when the amount is between zero and the total |
| INV-3 | — | — | non-property: the audit trail is infrastructure, kept by the order service's journal |

## Appendix B. Formal part

### E01-REQ-03.1

```alloy
assert E01_REQ_03_1 { always (all o: Order | o in Declined implies o.state = Open) }
```

Model file: `model/order.als`, `model/negative/E01_REQ_03_1.als`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| E01-REQ-03.1 | Alloy | check E01_REQ_03_1 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-03.1 | Alloy | negative: check E01_REQ_03_1 (model/negative/E01_REQ_03_1.als) | for 4 but 10 steps | counterexample |
| E01-REQ-03.1 | Alloy | run witness_E01_REQ_03_1 (model/order.als) | for 4 but 10 steps | satisfiable |

### E01-REQ-03.2

```alloy
assert E01_REQ_03_2 { always (all o: Order | o in Declined implies no o.charges) }
```

Model file: `model/order.als`, `model/negative/E01_REQ_03_2.als`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| E01-REQ-03.2 | Alloy | check E01_REQ_03_2 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-03.2 | Alloy | negative: check E01_REQ_03_2 (model/negative/E01_REQ_03_2.als) | for 4 but 10 steps | counterexample |
| E01-REQ-03.2 | Alloy | run witness_E01_REQ_03_2 (model/order.als) | for 4 but 10 steps | satisfiable |

### E01-REQ-04

```alloy
assert E01_REQ_04 { always (all o: Order | (o.state in Open + Paid and o.state' = Cancelled) implies no o.charges') }
```

Model file: `model/order.als`, `model/negative/E01_REQ_04.als`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| E01-REQ-04 | Alloy | check E01_REQ_04 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-04 | Alloy | negative: check E01_REQ_04 (model/negative/E01_REQ_04.als) | for 4 but 10 steps | counterexample |
| E01-REQ-04 | Alloy | run witness_E01_REQ_04 (model/order.als) | for 4 but 10 steps | satisfiable |

### INV-1

```alloy
assert INV_1 { always (all o: Order | lone o.charges) }
```

Model file: `model/order.als`, `model/negative/INV_1.als`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| INV-1 | Alloy | check INV_1 (model/order.als) | for 4 but 10 steps | no counterexample |
| INV-1 | Alloy | negative: check INV_1 (model/negative/INV_1.als) | for 4 but 10 steps | counterexample |
| INV-1 | Alloy | run witness_INV_1 (model/order.als) | for 4 but 10 steps | satisfiable |

### INV-2

```z3
(assert (and (>= charged 0) (<= charged total)))
```

Model file: `out/req2spec-registry/declarations.smt2`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| INV-2 | Z3 | scenario | — | satisfiable |
