# Assumptions: epic-order-payment

## PayOrder

- repeat: A-001
- cancel: A-002
- concurrent: A-003
- failure: A-004
- bounds: n/a — the order total is fixed before payment
- permission: A-005
- deadline: A-006
- irreversible: A-007

## CancelOrder

- repeat: A-008
- cancel: n/a — cancelling a cancellation is not an action
- concurrent: A-009
- failure: n/a — cancelling makes no outside call
- bounds: n/a — no amount is entered
- permission: A-010
- deadline: n/a — an open order can be cancelled at any time
- irreversible: n/a — a cancelled order is never reopened, by INV-2

## Answers

- **A-001** [PayOrder/repeat]: Q: The customer pressed Pay twice and was charged twice. Is that allowed? — A: No. The second payment is rejected.
- **A-002** [PayOrder/cancel]: Q: The customer cancelled while the charge was pending, and the charge then settled. Is that allowed? — A: No. A pending charge blocks cancelling until it settles.
- **A-003** [PayOrder/concurrent]: Q: Two devices paid for the same order at the same moment and both were charged. Is that allowed? — A: No. Only one charge per order is ever accepted.
- **A-004** [PayOrder/failure]: Q: The provider took the money but the order stayed open after a crash. Is that allowed? — A: No. Reconciliation marks the order paid within one hour.
- **A-005** [PayOrder/permission]: Q: Another customer paid for Dana's order. Is that allowed? — A: Yes. Anyone may pay for an order.
- **A-006** [PayOrder/deadline]: Q: An order stayed unpaid for a month and was then paid. Is that allowed? — A: No. Unpaid orders are cancelled after 24 hours.
- **A-007** [PayOrder/irreversible]: Q: Support undid a charge without a refund. Is that allowed? — A: No. Money only goes back as a refund.
- **A-008** [CancelOrder/repeat]: Q: The customer pressed Cancel twice and got two refunds. Is that allowed? — A: No. The second cancel does nothing.
- **A-009** [CancelOrder/concurrent]: Q: Cancel and Pay arrived together; the order was cancelled and also charged. Is that allowed? — A: No. INV-2 forbids it.
- **A-010** [CancelOrder/permission]: Q: Another customer cancelled Dana's order. Is that allowed? — A: No. Only the buyer or support may cancel.
