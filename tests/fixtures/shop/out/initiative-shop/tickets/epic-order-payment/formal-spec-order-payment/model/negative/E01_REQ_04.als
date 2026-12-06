// Order lifecycle, Alloy 6 mutable-state style.
enum Status { Created, Paid, Cancelled }
sig Charge {}
sig Order { var state: one Status, var charges: set Charge }

pred keep[o: Order] { o.state' = o.state and o.charges' = o.charges }
pred others[o: Order] { all p: Order - o | keep[p] }

pred pay[o: Order] {
  o.state = Created
  o.state' = Paid
  some c: Charge | c not in Order.charges and o.charges' = o.charges + c
  others[o]
}
pred decline[o: Order] {
  o.state = Created
  o.state' = Created
  o.charges' = o.charges
  others[o]
}
pred cancel[o: Order] {
  o.state in Created + Paid
  o.state' = Cancelled
  o.charges' = o.charges
  others[o]
}
pred stutter { all o: Order | keep[o] }

fact init { all o: Order | o.state = Created and no o.charges }
fact trans { always (stutter or some o: Order | pay[o] or decline[o] or cancel[o]) }

assert INV_1 { always (all o: Order | lone o.charges) }
assert E01_REQ_01 { always (all o: Order | o.state = Paid implies not pay[o]) }
assert E01_REQ_03 { always (all o: Order | decline[o] implies o.state' = Created) }
assert E01_REQ_04 { always (all o: Order | (cancel[o] and o.state = Paid) implies no o.charges') }

check INV_1 for 4 but 10 steps
check E01_REQ_01 for 4 but 10 steps
check E01_REQ_03 for 4 but 10 steps
check E01_REQ_04 for 4 but 10 steps
run witness_INV_1 { eventually some o: Order | o.state = Paid } for 4 but 10 steps
run witness_E01_REQ_01 { eventually some o: Order | pay[o] } for 4 but 10 steps
run witness_E01_REQ_03 { eventually some o: Order | decline[o] } for 4 but 10 steps
run witness_E01_REQ_04 { eventually some o: Order | cancel[o] and o.state = Paid } for 4 but 10 steps
