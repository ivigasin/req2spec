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

This specification covers the order payment epic of the shop: paying an order, declining a charge,
cancelling an open or a paid order, and refunding a paid order.

In scope: the order and payment services and the rules that keep an order from being charged twice
or charged after it was cancelled.

Out of scope: charge telemetry, audit logging and authorization, which other BMAD requirements cover.

## 2. Glossary

### Events

- **OrderPaid**: the payment service charged the order total.
- **OrderCancelled**: the order service marked the order cancelled.

### Commands

- **PayOrder**: a customer submits payment for an order.
- **CancelOrder**: a customer cancels an order.

### Entities

- **Order**: a customer's purchase; open, paid or cancelled.

### Actors

- **Customer**: a person who buys from the shop.

### Values

- **OrderTotal**: the amount charged for an order.

### Irreversible actions

- **PayOrder**: a charge cannot be undone, only refunded.

## 3. Modules

### orders

Data items: order.status, payment.charge, charge.declined

Properties:
- E01-REQ-01: Paying an open order charges the order total once; paying a paid order is rejected.
- E01-REQ-03: A declined charge leaves the order open.
- E01-REQ-04: Cancelling an open order cancels it, and cancelling a paid order refunds it.
- INV-1: An order is charged at most once.
- INV-2: A cancelled order is never charged.

### payments

Data items: payment.refund

Properties:
- none

## 4. State machines

### Order

| From | Command/Event | Guard | To |
|---|---|---|---|
| Open | PayOrder / OrderPaid | the order is Open | Paid |
| Open | PayOrder declined | the order is Open | Open |
| Open | CancelOrder / OrderCancelled | the order is Open | Cancelled |
| Paid | CancelOrder / OrderCancelled | the order is Paid; the charge is refunded | Cancelled |

Forbidden:
- Paid to Paid: a paid order is never charged again
- Cancelled to Paid: a cancelled order is never charged
- Cancelled to Open: a cancelled order is never reopened

## 5. Properties by module

### orders

| Property | Statement | Enforced by | Checks | Source |
|---|---|---|---|---|
| E01-REQ-01 | Paying an open order charges the order total once; paying a paid order is rejected. | pre_action_check | L1: unit test pays an open order and a paid order; L2: property-based test: for any sequence of pay requests on one order, every payment after the first is rejected | E01-REQ-01, E01-REQ-02, A-006 |
| E01-REQ-03 | A declined charge leaves the order open. | transition | L1: unit test a declined charge leaves the order open | E01-REQ-03, A-004 |
| E01-REQ-04 | Cancelling an open order cancels it, and cancelling a paid order refunds it. | transition | L1: unit test cancelling an open and a paid order; L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with no charge | E01-REQ-04, E01-REQ-05, A-007, A-008 |
| INV-1 | An order is charged at most once. | storage_constraint | L2: property-based test: for any interleaving of pay requests on one order, at most one charge is stored; L3: runtime observer over the payment journal flags any order with a second charge; L4: Alloy check INV_1 for 4 but 10 steps (model/order.als) over every sequence of whole pay, decline and cancel steps; pay is atomic by the storage constraint | INV-1, A-001, A-003 |
| INV-2 | A cancelled order is never charged. | pre_action_check | L1: unit test a cancelled order cannot be charged | INV-2, A-002, A-009 |

### payments

| Property | Statement | Enforced by | Checks | Source |
|---|---|---|---|---|

## 6. Cross-cutting properties

| Property | Statement | Mechanism | Source |
|---|---|---|---|
| E01-REQ-04 | Cancelling an open order cancels it, and cancelling a paid order refunds it. | saga | E01-REQ-04, E01-REQ-05, A-007, A-008 |

## 7. Architect assumptions

- **A-001**: The customer pressed Pay twice and was charged twice. Is that allowed? — No. The second payment is rejected.
- **A-002**: The customer cancelled while the charge was pending, and the charge then settled. Is that allowed? — No. A pending charge blocks cancelling until it settles.
- **A-003**: Two devices paid for the same order at the same moment and both were charged. Is that allowed? — No. Only one charge per order is ever accepted.
- **A-004**: The provider took the money but the order stayed open after a crash. Is that allowed? — No. Reconciliation marks the order paid within one hour.
- **A-005**: Another customer paid for Dana's order. Is that allowed? — Yes. Anyone may pay for an order.
- **A-006**: An order stayed unpaid for a month and was then paid. Is that allowed? — No. Unpaid orders are cancelled after 24 hours.
- **A-007**: Support undid a charge without a refund. Is that allowed? — No. Money only goes back as a refund.
- **A-008**: The customer pressed Cancel twice and got two refunds. Is that allowed? — No. The second cancel does nothing.
- **A-009**: Cancel and Pay arrived together; the order was cancelled and also charged. Is that allowed? — No. INV-2 forbids it.
- **A-010**: Another customer cancelled Dana's order. Is that allowed? — No. Only the buyer or support may cancel.

## 8. Required checks

- E01-REQ-01: L1: unit test pays an open order and a paid order
- E01-REQ-01: L2: property-based test: for any sequence of pay requests on one order, every payment after the first is rejected
- E01-REQ-03: L1: unit test a declined charge leaves the order open
- E01-REQ-04: L1: unit test cancelling an open and a paid order
- E01-REQ-04: L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with no charge
- INV-1: L2: property-based test: for any interleaving of pay requests on one order, at most one charge is stored
- INV-1: L3: runtime observer over the payment journal flags any order with a second charge
- INV-1: L4: Alloy check INV_1 for 4 but 10 steps (model/order.als) over every sequence of whole pay, decline and cancel steps; pay is atomic by the storage constraint
- INV-2: L1: unit test a cancelled order cannot be charged

## 9. Story binding

Stories are bound to these properties by BMAD. Run `req2spec.py trace`; the result is in `story-binding.md` beside this file.

## Appendix A. Traceability

| Source | Property | Module | Check |
|---|---|---|---|
| A-001 | INV-1 | orders | L2: property-based test: for any interleaving of pay requests on one order, at most one charge is stored; L3: runtime observer over the payment journal flags any order with a second charge; L4: Alloy check INV_1 for 4 but 10 steps (model/order.als) over every sequence of whole pay, decline and cancel steps; pay is atomic by the storage constraint |
| A-002 | INV-2 | orders | L1: unit test a cancelled order cannot be charged |
| A-003 | INV-1 | orders | L2: property-based test: for any interleaving of pay requests on one order, at most one charge is stored; L3: runtime observer over the payment journal flags any order with a second charge; L4: Alloy check INV_1 for 4 but 10 steps (model/order.als) over every sequence of whole pay, decline and cancel steps; pay is atomic by the storage constraint |
| A-004 | E01-REQ-03 | orders | L1: unit test a declined charge leaves the order open |
| A-005 | — | — | non-property: anyone may pay, no restriction to formalize |
| A-006 | E01-REQ-01 | orders | L1: unit test pays an open order and a paid order; L2: property-based test: for any sequence of pay requests on one order, every payment after the first is rejected |
| A-007 | E01-REQ-04 | orders | L1: unit test cancelling an open and a paid order; L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with no charge |
| A-008 | E01-REQ-04 | orders | L1: unit test cancelling an open and a paid order; L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with no charge |
| A-009 | INV-2 | orders | L1: unit test a cancelled order cannot be charged |
| A-010 | — | — | non-property: authorization is outside the formal model |
| CAP-1 | — | — | non-property: a capability label; its behaviour is stated by the requirements |
| E01-REQ-01 | E01-REQ-01 | orders | L1: unit test pays an open order and a paid order; L2: property-based test: for any sequence of pay requests on one order, every payment after the first is rejected |
| E01-REQ-02 | E01-REQ-01 | orders | L1: unit test pays an open order and a paid order; L2: property-based test: for any sequence of pay requests on one order, every payment after the first is rejected |
| E01-REQ-03 | E01-REQ-03 | orders | L1: unit test a declined charge leaves the order open |
| E01-REQ-04 | E01-REQ-04 | orders | L1: unit test cancelling an open and a paid order; L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with no charge |
| E01-REQ-05 | E01-REQ-04 | orders | L1: unit test cancelling an open and a paid order; L2: property-based test: for any interleaving of pay and cancel requests on one order, a cancelled order ends with no charge |
| E01-REQ-06 | — | — | non-property: telemetry, not domain behaviour |
| INV-1 | INV-1 | orders | L2: property-based test: for any interleaving of pay requests on one order, at most one charge is stored; L3: runtime observer over the payment journal flags any order with a second charge; L4: Alloy check INV_1 for 4 but 10 steps (model/order.als) over every sequence of whole pay, decline and cancel steps; pay is atomic by the storage constraint |
| INV-2 | INV-2 | orders | L1: unit test a cancelled order cannot be charged |
| INV-3 | — | — | non-property: audit logging is infrastructure |

## Appendix B. Formal part

### E01-REQ-01

```alloy
assert E01_REQ_01 { always (all o: Order | o.state = Paid implies o.charges' in o.charges) }
```

Model file: `model/order.als`, `model/negative/E01_REQ_01.als`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| E01-REQ-01 | Alloy | check E01_REQ_01 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-01 | Alloy | negative: check E01_REQ_01 (model/negative/E01_REQ_01.als) | for 4 but 10 steps | counterexample |
| E01-REQ-01 | Alloy | run witness_E01_REQ_01 (model/order.als) | for 4 but 10 steps | satisfiable |

### E01-REQ-03

```alloy
assert E01_REQ_03 { always (all o: Order | o in Declined implies o.state = Open) }
```

Model file: `model/order.als`, `model/negative/E01_REQ_03.als`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| E01-REQ-03 | Alloy | check E01_REQ_03 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-03 | Alloy | negative: check E01_REQ_03 (model/negative/E01_REQ_03.als) | for 4 but 10 steps | counterexample |
| E01-REQ-03 | Alloy | run witness_E01_REQ_03 (model/order.als) | for 4 but 10 steps | satisfiable |

### E01-REQ-04

```alloy
assert E01_REQ_04 { always (all o: Order | (o.state = Paid and o.state' = Cancelled) implies no o.charges') }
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
(assert (not (and cancelled charged)))
```

Model file: `out/req2spec-registry/declarations.smt2`

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| INV-2 | Z3 | scenario | — | satisfiable |
