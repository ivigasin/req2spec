# Verification log: epic-order-payment

| Property | Tool | Command | Scope | Result |
|---|---|---|---|---|
| E01-REQ-03.1 | Alloy | check E01_REQ_03_1 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-03.1 | Alloy | negative: check E01_REQ_03_1 (model/negative/E01_REQ_03_1.als) | for 4 but 10 steps | counterexample |
| E01-REQ-03.1 | Alloy | run witness_E01_REQ_03_1 (model/order.als) | for 4 but 10 steps | satisfiable |
| E01-REQ-03.2 | Alloy | check E01_REQ_03_2 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-03.2 | Alloy | negative: check E01_REQ_03_2 (model/negative/E01_REQ_03_2.als) | for 4 but 10 steps | counterexample |
| E01-REQ-03.2 | Alloy | run witness_E01_REQ_03_2 (model/order.als) | for 4 but 10 steps | satisfiable |
| E01-REQ-04 | Alloy | check E01_REQ_04 (model/order.als) | for 4 but 10 steps | no counterexample |
| E01-REQ-04 | Alloy | negative: check E01_REQ_04 (model/negative/E01_REQ_04.als) | for 4 but 10 steps | counterexample |
| E01-REQ-04 | Alloy | run witness_E01_REQ_04 (model/order.als) | for 4 but 10 steps | satisfiable |
| INV-1 | Alloy | check INV_1 (model/order.als) | for 4 but 10 steps | no counterexample |
| INV-1 | Alloy | negative: check INV_1 (model/negative/INV_1.als) | for 4 but 10 steps | counterexample |
| INV-1 | Alloy | run witness_INV_1 (model/order.als) | for 4 but 10 steps | satisfiable |
| INV-2 | Z3 | scenario | — | satisfiable |
