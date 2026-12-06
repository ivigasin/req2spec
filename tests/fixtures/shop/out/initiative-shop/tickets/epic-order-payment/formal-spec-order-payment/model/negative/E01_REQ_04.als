// Order lifecycle, Alloy 6 mutable-state style.
enum Status { Open, Paid, Cancelled }
sig Charge {}
sig Order { var state: one Status, var charges: set Charge }
// the orders whose charge was declined in the step that just happened
var sig Declined in Order {}

pred keep[o: Order] { o.state' = o.state and o.charges' = o.charges }
pred others[o: Order] { all p: Order - o | keep[p] }

pred pay[o: Order] {
  o.state = Open
  o.state' = Paid
  some c: Charge | c not in Order.charges and o.charges' = o.charges + c
  others[o]
  no Declined'
}
pred decline[o: Order] {
  o.state = Open
  o.state' = Open
  o.charges' = o.charges
  others[o]
  Declined' = o
}
pred cancel[o: Order] {
  o.state in Open + Paid
  o.state' = Cancelled
  o.charges' = o.charges
  others[o]
  no Declined'
}
pred stutter { all o: Order | keep[o] and no Declined' }

fact init { all o: Order | o.state = Open and no o.charges and no Declined }
fact trans { always (stutter or some o: Order | pay[o] or decline[o] or cancel[o]) }

assert INV_1 { always (all o: Order | lone o.charges) }
assert E01_REQ_01 { always (all o: Order | o.state = Paid implies o.charges' in o.charges) }
assert E01_REQ_03 { always (all o: Order | o in Declined implies o.state = Open) }
assert E01_REQ_04 { always (all o: Order | (o.state = Paid and o.state' = Cancelled) implies no o.charges') }

check INV_1 for 4 but 10 steps
check E01_REQ_01 for 4 but 10 steps
check E01_REQ_03 for 4 but 10 steps
check E01_REQ_04 for 4 but 10 steps
run witness_INV_1 { eventually some o: Order | o.state = Paid } for 4 but 10 steps
run witness_E01_REQ_01 { eventually some o: Order | o.state = Paid and o.state' = Cancelled } for 4 but 10 steps
run witness_E01_REQ_03 { eventually some Declined } for 4 but 10 steps
run witness_E01_REQ_04 { eventually some o: Order | o.state = Paid and o.state' = Cancelled } for 4 but 10 steps
