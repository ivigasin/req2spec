// model/negative/E01_REQ_03_2.als: model/order.als with one change, so that check E01_REQ_03_2 must fail.
// model/order.als: the Order lifecycle of 05-automata.md, Alloy 6 mutable-state style.
// One pred per row of the state table; the guard is the first line of each pred.
enum Status { Open, Paid, Cancelled }
sig Charge {}
sig Order { var state: one Status, var charges: set Charge }
// the orders whose charge the provider declined in the step that just happened
var sig Declined in Order {}
// the orders cancelled in the step that just happened
var sig CancelledNow in Order {}

pred keep[o: Order] { o.state' = o.state and o.charges' = o.charges }
pred others[o: Order] { all p: Order - o | keep[p] }

// Open -- PayOrder / OrderPaid --> Paid
pred pay[o: Order] {
  o.state = Open                                   // guard
  o.state' = Paid
  some c: Charge | c not in Order.charges and o.charges' = o.charges + c
  others[o]
  no Declined'
  no CancelledNow'
}
// Open -- PayOrder / ChargeDeclined --> Open
pred decline[o: Order] {
  o.state = Open                                   // guard
  o.state' = Open
  some c: Charge | c not in Order.charges and o.charges' = o.charges + c  // effect changed
  others[o]
  Declined' = o
  no CancelledNow'
}
// Open or Paid -- CancelOrder / OrderCancelled (and OrderRefunded when paid) --> Cancelled
pred cancel[o: Order] {
  o.state in Open + Paid                           // guard
  o.state' = Cancelled
  no o.charges'                                    // any charge taken is refunded
  others[o]
  no Declined'
  CancelledNow' = o
}
pred stutter { all o: Order | keep[o] and no Declined' and no CancelledNow' }

fact init { all o: Order | o.state = Open and no o.charges and no Declined and no CancelledNow }
fact trans { always (stutter or some o: Order | pay[o] or decline[o] or cancel[o]) }

// One assert per Alloy property of the registry; the text is the property's `formal`.
assert INV_1 { always (all o: Order | lone o.charges) }
assert E01_REQ_03_1 { always (all o: Order | o in Declined implies o.state = Open) }
assert E01_REQ_03_2 { always (all o: Order | o in Declined implies no o.charges) }
assert E01_REQ_04 { always (all o: Order | o in CancelledNow implies (o.state = Cancelled and no o.charges)) }

// Each pay step is atomic: one step takes the guard and the charge together. That is the
// storage constraint of INV-1 (one charge row per order), which serializes two clients' pay
// requests on one order. The model does not interleave the halves of two requests; INV_1 is
// checked over every sequence of whole pay, decline and cancel steps within the scope.
check INV_1 for 4 but 10 steps
check E01_REQ_03_1 for 4 but 10 steps
check E01_REQ_03_2 for 4 but 10 steps
check E01_REQ_04 for 4 but 10 steps

// Non-vacuity: the situation each property talks about is reachable.
run witness_INV_1 { eventually some o: Order | o.state = Paid } for 4 but 10 steps
run witness_E01_REQ_03_1 { eventually some Declined } for 4 but 10 steps
run witness_E01_REQ_03_2 { eventually (some Declined and eventually (some o: Order | o.state = Paid)) } for 4 but 10 steps
run witness_E01_REQ_04 { eventually (some o: Order | o.state = Paid and after o in CancelledNow) } for 4 but 10 steps
