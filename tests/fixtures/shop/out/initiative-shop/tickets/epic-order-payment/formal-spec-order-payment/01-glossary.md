# Glossary: epic-order-payment

## Events

- **OrderPaid** (E01-REQ-01): the payment service charged the order total.
- **OrderCancelled** (INV-2): the order service marked the order cancelled.

## Commands

- **PayOrder** (E01-REQ-01, E01-REQ-02, E01-REQ-03, INV-1): a customer submits payment for an order.
- **CancelOrder** (E01-REQ-04, E01-REQ-05, INV-2): a customer cancels an order.

## Entities

- **Order** [lifecycle] (INV-1, INV-2, INV-3): a customer's purchase; open, paid or cancelled.

## Actors

- **Customer** (E01-REQ-01): a person who buys from the shop.

## Values

- **OrderTotal** (E01-REQ-01, E01-REQ-05): the amount charged for an order.

## Irreversible actions

- **PayOrder** (E01-REQ-01): a charge cannot be undone, only refunded.

## Not domain statements

- E01-REQ-06: telemetry for OKR-1, not domain behaviour.
- CAP-1: a capability label; its behaviour is stated by E01-REQ-01 to E01-REQ-06.
