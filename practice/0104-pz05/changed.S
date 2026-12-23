.intel_syntax noprefix
.text
.globl changed
.type changed, @function
# uint16 register values widened to int; non-negative threshold
changed:
    mov eax, edi
    sub eax, esi
    mov ecx, eax
    neg ecx
    cmovs ecx, eax
    cmp ecx, edx
    setge al
    movzx eax, al
    ret
.size changed, .-changed
.section .note.GNU-stack,"",@progbits
