sig Node { next: lone Node }
fact acyclic { no n: Node | n in n.^next }
assert NoSelfLoop { no n: Node | n.next = n }
check NoSelfLoop for 4
pred witness { some this/next }
run witness for 4
