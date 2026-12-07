---
task: epic-order-payment
container: out/initiative-shop/tickets/epic-order-payment
sources:
- out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md
- out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md
- out/initiative-shop/initiative-shop.md
- out/initiative-shop/prd-shop/prd-shop.md
source_sha256:
  out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md: 1a39c07bdff7d1c6270fa147ed6b543bed452464c96e3f8bf1e58d0ae2be8797
  out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md: 82f8fcb323e6e75ce123fb545c635759c6455024de67fe8af4b5f296afae4017
  out/initiative-shop/initiative-shop.md: 4d0e585377f8348238a145fae4d44d7213ce4b235916408065335dd9cefb251b
  out/initiative-shop/prd-shop/prd-shop.md: 99de9d5e4cfe1dc61ea03d157bc5c379c2200289c95706f6ffab37aed2e3a3e4
---
# Requirements: epic-order-payment

- **INV-1**: Charge once: Each order shall be charged at most once.
- **INV-2**: No overcharge: The payment service shall never charge an order more than the order total.
- **E01-REQ-01**: Pay: WHEN a customer submits payment for an open order, the payment service shall charge the order total.
- **E01-REQ-02**: Repeated pay: IF a customer submits payment for a paid order, THEN the payment service shall reject the payment.
- **E01-REQ-03**: Declined charge: IF the payment provider declines a charge, THEN the order service shall keep the order open and shall record no charge for the order.
- **E01-REQ-04**: Cancel: WHEN a customer cancels an open or paid order, the order service shall mark the order cancelled and the payment service shall refund any charge taken for it.
- **E01-REQ-05**: Refund receipt: WHEN the payment service refunds an order, the notification service shall send the customer a refund receipt.
- **E01-REQ-06**: (OKR-1) — Charge telemetry: WHEN a charge finishes, the telemetry service shall record the charge duration.
- **CAP-1**: Order payment
- **INV-3**: Audit trail: The order service shall record every order state change.
