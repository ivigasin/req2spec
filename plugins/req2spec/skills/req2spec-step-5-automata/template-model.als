// model/order.als: the Order lifecycle of 05-automata.md, Alloy 6 mutable-state style.
// One pred per row of the state table; the guard is the first line of each pred.
enum Status { Open, Paid, Cancelled }
sig Charge {}
sig Order { var state: one Status, var charges: set Charge }

pred keep[o: Order] { o.state' = o.state and o.charges' = o.charges }
pred others[o: Order] { all p: Order - o | keep[p] }

pred pay[o: Order] {
  o.state = Open                                   // guard
  o.state' = Paid
  some c: Charge | c not in Order.charges and o.charges' = o.charges + c
  others[o]
}
pred cancel[o: Order] {
  o.state in Open + Paid                           // guard
  o.state' = Cancelled
  no o.charges'                                    // a paid order is refunded
  others[o]
}
pred stutter { all o: Order | keep[o] }

fact init { all o: Order | o.state = Open and no o.charges }
fact trans { always (stutter or some o: Order | pay[o] or cancel[o]) }

// One assert per Alloy property of the registry, named after its id (INV-1 -> INV_1), and the
// assert text equal to the property's `formal`. State the effect over a transition or over all
// reachable states; never restate a guard.
assert INV_1 { always (all o: Order | lone o.charges) }
assert E01_REQ_04 { always (all o: Order | (o.state = Paid and o.state' = Cancelled) implies no o.charges') }

check INV_1 for 4 but 10 steps
check E01_REQ_04 for 4 but 10 steps

// Non-vacuity: the situation the property talks about is reachable.
run witness_INV_1 { eventually some o: Order | o.state = Paid } for 4 but 10 steps
run witness_E01_REQ_04 { eventually some o: Order | o.state = Paid and o.state' = Cancelled } for 4 but 10 steps

// Negative model: model/negative/INV_1.als is a copy of this file with the guard that protects
// INV-1 removed (here `o.state = Open` in pay). Its own `check INV_1 for 4 but 10 steps` must
// find a counterexample.
