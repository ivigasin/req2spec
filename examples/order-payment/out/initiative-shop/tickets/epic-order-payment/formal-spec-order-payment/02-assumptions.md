# Assumptions: epic-order-payment

## PayOrder

- repeat: A-001
- cancel: A-002
- concurrent: A-003
- failure: A-004
- bounds: A-005
- permission: A-006
- deadline: A-007
- irreversible: A-008

## CancelOrder

- repeat: A-009
- cancel: n/a — cancelling a cancellation is not an action
- concurrent: A-010
- failure: n/a — a refund that fails midway is retried by the saga of the chosen boundaries, by E01-REQ-04
- bounds: n/a — no amount is entered; the refund is the charge taken, by E01-REQ-04
- permission: A-011
- deadline: n/a — an open or paid order can be cancelled at any time
- irreversible: n/a — a cancelled order is never reopened, and its charge is refunded by E01-REQ-04

## Answers

- **A-001** [PayOrder/repeat]: Q: The customer pressed Pay twice and was charged twice. Is that allowed? — A: No. The second payment is rejected.
- **A-002** [PayOrder/cancel]: Q: The customer cancelled while the charge was pending, and the charge then settled. Is that allowed? — A: No. A pending charge blocks cancelling until it settles.
- **A-003** [PayOrder/concurrent]: Q: Two devices paid for the same order at the same moment and both were charged. Is that allowed? — A: No. Only one charge per order is ever accepted.
- **A-004** [PayOrder/failure]: Q: The provider took the money but the order stayed open after a crash, and the customer paid again. Is that allowed? — A: No. Reconciliation with the provider marks the order paid within one hour, and never charges it again.
- **A-005** [PayOrder/bounds]: Q: The order total was 40.00 and the provider was asked for 80.00 because a discount was applied the wrong way. Is that allowed? — A: No. A charge is never more than the order total.
- **A-006** [PayOrder/permission]: Q: Another customer paid for Dana's order. Is that allowed? — A: Yes. Anyone may pay for an order.
- **A-007** [PayOrder/deadline]: Q: An order stayed unpaid for a month and was then paid. Is that allowed? — A: Yes. Open orders have no payment deadline in this epic.
- **A-008** [PayOrder/irreversible]: Q: Support undid a charge without a refund. Is that allowed? — A: No. Money only goes back as a refund.
- **A-009** [CancelOrder/repeat]: Q: The customer pressed Cancel twice and got two refunds. Is that allowed? — A: No. The second cancel does nothing.
- **A-010** [CancelOrder/concurrent]: Q: Cancel and Pay arrived together; the order ended cancelled and still charged. Is that allowed? — A: No. A cancelled order holds no charge: it is refunded.
- **A-011** [CancelOrder/permission]: Q: Another customer cancelled Dana's order. Is that allowed? — A: No. Only the buyer or support may cancel.
