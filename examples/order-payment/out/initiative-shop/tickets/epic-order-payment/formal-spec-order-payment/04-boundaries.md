# Boundaries: epic-order-payment

## Variant A

Orders owns the order status, the order total, the charge and the declined-charge event: taking
the money and marking the order paid happen in one transaction. Payments owns refunds, which go
through the provider's refund API on their own schedule. Cancelling a paid order changes the order
status and the charge in Orders and needs a refund from Payments, so E01-REQ-04 is
cross-cutting.

## Variant B

Orders owns everything the payment flow touches, refunds included; shipping is split off. No
property of this task spans two modules, so nothing is cross-cutting. The cost is one large module
that also waits on the provider's slow refund API.

## Decision

Variant A. Refunds stay in their own module so that a slow refund never holds an order
transaction. The only cross-cutting property, E01-REQ-04, is handled by a saga: Orders marks the
order cancelled and asks Payments for the refund; the step is retried until the refund is
confirmed, and the order is never reopened.
