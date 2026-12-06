# Boundaries: epic-order-payment

## Variant A

Orders owns the order status, the charge and the declined-charge event. Payments owns only
refunds. Cancelling a paid order touches both modules, so E01-REQ-04 is cross-cutting.

## Variant B

Orders owns everything the payment flow touches; shipping is split off. No property of this
task spans two modules, so nothing is cross-cutting.

## Decision

Variant A. The only cross-cutting property, E01-REQ-04, is handled by a saga.
