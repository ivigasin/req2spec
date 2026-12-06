# State machines: epic-order-payment

## Order

| From | Command/Event | Guard | To |
|---|---|---|---|
| Created | PayOrder / OrderPaid | the order is Created | Paid |
| Created | PayOrder declined | the order is Created | Created |
| Created | CancelOrder / OrderCancelled | the order is Created | Cancelled |
| Paid | CancelOrder / OrderCancelled | the order is Paid; the charge is refunded | Cancelled |

Forbidden:
- Paid to Paid: a paid order is never charged again
- Cancelled to Paid: a cancelled order is never charged
- Cancelled to Created: a cancelled order is never reopened
