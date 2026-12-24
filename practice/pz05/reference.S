.text
.globl exceeds_deadband
.type exceeds_deadband, @function

exceeds_deadband:
    xorl %eax, %eax
    cmpq %rsi, %rdi
    setae %al
    ret

.size exceeds_deadband, .-exceeds_deadband
.section .note.GNU-stack,"",@progbits
