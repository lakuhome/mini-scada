set pagination off
set debuginfod enabled off
set breakpoint pending on
break check_deadband
run
frame
info args
info locals
bt 3
disassemble /s check_deadband
tbreak *exceeds_deadband
continue
info registers rdi rsi rsp rbx rbp r12 r13 r14 r15
x/gx $rsp
x/i *(void **)$rsp
finish
p/d $eax
continue
info args
tbreak *exceeds_deadband
continue
info registers rdi rsi rsp
x/gx $rsp
x/i *(void **)$rsp
finish
p/d $eax
disable 1
continue
