"""4-bit ALU için Python düzeyinde 2048 örnek üzerinde bağımsız mantık kontrolü.
Bu, SystemVerilog RTL formel eşdeğerlik kanıtının YERİNE GEÇMEZ.
"""
import itertools

MASK=0xF

def reference(a,b,op):
    return [lambda:(a+b)&MASK,lambda:(a-b)&MASK,lambda:a&b,
            lambda:a|b,lambda:a^b,lambda:(a<<(b&3))&MASK,
            lambda:a>>(b&3),lambda:0][op]()

def candidate(a,b,op):
    sub=int(op==1)
    arith=(a+(b^(MASK if sub else 0))+sub)&MASK
    if op in (0,1):return arith
    return reference(a,b,op)

def faulty(a,b,op):
    if op==5:return (a << ((b>>1)&3))&MASK
    return reference(a,b,op)

def test_candidate_python_behavior_all_inputs():
    for a,b,op in itertools.product(range(16),range(16),range(8)):
        assert candidate(a,b,op)==reference(a,b,op)

def test_faulty_python_behavior_has_counterexample():
    counterexamples=[(a,b,op) for a,b,op in itertools.product(range(16),range(16),range(8))
                     if faulty(a,b,op)!=reference(a,b,op)]
    assert counterexamples
    assert (1,1,5) in counterexamples
