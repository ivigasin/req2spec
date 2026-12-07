# Glossary: epic-order-payment

## Events

- **OrderPaid** (E01-REQ-01): the payment service charged the order total.
- **ChargeDeclined** (E01-REQ-03): the payment provider refused a charge for the order.
- **OrderCancelled** (E01-REQ-04): the order service marked the order cancelled.
- **OrderRefunded** (E01-REQ-04): the payment service paid the charge back to the customer.

## Commands

- **PayOrder** (E01-REQ-01, E01-REQ-02, E01-REQ-03, INV-1, INV-2): a customer submits payment for an order.
- **CancelOrder** (E01-REQ-04): a customer cancels an order.

## Entities

- **Order** [lifecycle] (INV-1, INV-3, E01-REQ-04): a customer's purchase, with its total; open, paid or cancelled.

## Actors

- **Customer** (E01-REQ-01, E01-REQ-04): a person who buys from the shop.
- **PaymentProvider** (E01-REQ-03): the outside service that takes and returns the money.

## Values

- **OrderTotal** (E01-REQ-01, INV-2): the amount charged for an order, fixed before payment.

## Irreversible actions

- **PayOrder** (INV-1): a charge cannot be undone, only refunded.

## Not domain statements

- E01-REQ-05: a receipt sent to the customer, not order or payment state.
- E01-REQ-06: telemetry for OKR-1, not domain behaviour.
- CAP-1: a capability label; its behaviour is stated by E01-REQ-01 to E01-REQ-05.
