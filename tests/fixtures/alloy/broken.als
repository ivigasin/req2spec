sig Node { next: lone Node }
assert NoSelfLoop { no n: Node | n.next = n }
check NoSelfLoop for 4
pred witness { some this/next }
