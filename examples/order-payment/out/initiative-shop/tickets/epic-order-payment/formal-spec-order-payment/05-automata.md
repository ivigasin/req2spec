# State machines: epic-order-payment

## Order

| From | Command/Event | Guard | To |
|---|---|---|---|
| Open | PayOrder / OrderPaid | the order is Open | Paid |
| Open | PayOrder / ChargeDeclined | the order is Open | Open |
| Open | CancelOrder / OrderCancelled | the order is Open | Cancelled |
| Paid | CancelOrder / OrderCancelled, OrderRefunded | the order is Paid; the charge is refunded | Cancelled |

Forbidden:
- Paid to Paid: a paid order is never charged again
- Cancelled to Paid: a cancelled order is never charged
- Cancelled to Open: a cancelled order is never reopened
