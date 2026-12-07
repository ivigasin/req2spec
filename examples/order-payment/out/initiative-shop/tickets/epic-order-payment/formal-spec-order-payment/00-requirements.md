---
task: epic-order-payment
container: out/initiative-shop/tickets/epic-order-payment
sources:
- out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md
- out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md
- out/initiative-shop/initiative-shop.md
- out/initiative-shop/prd-shop/prd-shop.md
source_sha256:
  out/initiative-shop/tickets/epic-order-payment/epic-order-payment.md: a4f98acc3c308108dae42ccf5ab9abbae224843a9c4067ba88f14ea15c5e4087
  out/initiative-shop/tickets/epic-order-payment/prd-epic-order-payment/prd-epic-order-payment.md: 2af9fbc5136dce93aafcd8de0fa24601927f48c1fba10e7ab1d1bbed19811961
  out/initiative-shop/initiative-shop.md: 4d0e585377f8348238a145fae4d44d7213ce4b235916408065335dd9cefb251b
  out/initiative-shop/prd-shop/prd-shop.md: 99de9d5e4cfe1dc61ea03d157bc5c379c2200289c95706f6ffab37aed2e3a3e4
---
# Requirements: epic-order-payment

- **INV-1**: Charge once: Each order shall be charged at most once.
- **INV-2**: No overcharge: The payment service shall never charge an order more than the order total.
- **E01-REQ-01**: Pay: WHEN a customer submits payment for an open order, the payment service shall charge the order total.
- **E01-REQ-02**: Repeated pay: IF a customer submits payment for a paid order, THEN the payment service shall reject the payment.
- **E01-REQ-03**: Declined charge: IF the payment provider declines a charge, THEN the order service shall keep the order open and shall record no charge for the order.
- **E01-REQ-04**: Cancel: WHEN a customer cancels an open order, the order service shall mark the order cancelled.
- **E01-REQ-05**: Refund: WHEN a customer cancels a paid order, the payment service shall refund the order total.
- **E01-REQ-06**: (OKR-1) — Charge telemetry: WHEN a charge finishes, the telemetry service shall record the charge duration.
- **CAP-1**: Order payment
- **INV-3**: Audit trail: The order service shall record every order state change.
