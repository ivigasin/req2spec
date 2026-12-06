---
task: epic-order-payment
container: out/initiative-shop/tickets/epic-order-payment
sources:
- out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md
- out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md
- out/initiative-shop/initiative-shop.md
- out/initiative-shop/prd-shop/prd-shop.md
---
# Requirements: epic-order-payment

- **INV-1**: Charge once: Each order shall be charged at most once.
- **INV-2**: No charge after cancel: IF an order is cancelled, THEN the payment service shall not charge the order.
- **E01-REQ-01**: Pay: WHEN a customer submits payment for an open order, the payment service shall charge the order total.
- **E01-REQ-02**: Repeated pay: IF a customer submits payment for a paid order, THEN the payment service shall reject the payment.
- **E01-REQ-03**: Declined charge: IF the payment provider declines a charge, THEN the order service shall keep the order open.
- **E01-REQ-04**: Cancel: WHEN a customer cancels an open order, the order service shall mark the order cancelled.
- **E01-REQ-05**: Refund: WHEN a customer cancels a paid order, the payment service shall refund the order total.
- **E01-REQ-06**: (OKR-1) — Charge telemetry: WHEN a charge finishes, the telemetry service shall record the charge duration.
- **INV-3**: Audit trail: The order service shall record every order state change.
