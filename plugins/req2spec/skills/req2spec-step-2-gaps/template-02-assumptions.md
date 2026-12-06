# Assumptions: epic-order-payment

## PayOrder

- repeat: A-001
- cancel: n/a — an order cannot be cancelled while its charge is pending, by INV-2
- concurrent: A-002
- failure: A-003
- bounds: n/a — the order total is fixed before payment
- permission: A-004
- deadline: n/a — an open order can be paid at any time
- irreversible: A-005

## Answers

- **A-001** [PayOrder/repeat]: Q: The customer pressed Pay twice and was charged twice. Is that allowed? — A: No. The second payment is rejected.
- **A-002** [PayOrder/concurrent]: Q: Two devices paid for the same order at the same moment and both were charged. Is that allowed? — A: No. Only one charge per order is ever accepted.
- **A-003** [PayOrder/failure]: Q: The provider took the money but the order stayed open after a crash. Is that allowed? — A: No. Reconciliation marks the order paid within one hour.
- **A-004** [PayOrder/permission]: Q: Another customer paid for Dana's order. Is that allowed? — A: Yes. Anyone may pay for an order.
- **A-005** [PayOrder/irreversible]: Q: Support undid a charge without a refund. Is that allowed? — A: No. Money only goes back as a refund.
