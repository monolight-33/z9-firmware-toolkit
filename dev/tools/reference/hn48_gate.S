.text
.global hn48_gate
.type hn48_gate,%function
hn48_gate:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    movz x16, #0xfaa0
    movk x16, #0x410f, lsl #16
    blr x16
    mov w1, w0
    movz x16, #0xd320
    movk x16, #0x0fff, lsl #16
    movk x16, #0x000a, lsl #32
    ldr w17, [x16]
    mov w2, #0x4e48
    movk w2, #0x3834, lsl #16
    cmp w17, w2
    b.eq .Lmagic_ok
    str xzr, [x16]
    str xzr, [x16, #8]
    str xzr, [x16, #16]
    str xzr, [x16, #24]
    str w2, [x16]
.Lmagic_ok:
    mov w2, w1
    ldr w17, [x16, #4]
    cbz w17, .Lcheckarm
    isb
    mrs x3, cntvct_el0
    mrs x4, cntfrq_el0
    ldr x5, [x16, #8]
    cmp x3, x5
    b.lo .Lstale
    sub x6, x3, x5
    lsl x7, x4, #1
    cmp x6, x7
    b.hi .Lstale
    str x3, [x16, #8]
    b .Lswap
.Lstale:
    str wzr, [x16, #4]
.Lcheckarm:
    cmp w1, #0x206
    b.eq .Larm
    cmp w1, #0x207
    b.eq .Larm
    cmp w1, #0x218
    b.eq .Larm
    cmp w1, #0x21c
    b.eq .Larm
    cmp w1, #0x20b
    b.eq .Larm
    cmp w1, #0x20c
    b.eq .Larm
    b .Lret_stock
.Larm:
    isb
    mrs x3, cntvct_el0
    str x3, [x16, #8]
    mov w17, #1
    str w17, [x16, #4]
    b .Lret_stock
.Lswap:
    cmp w1, #0x206
    b.eq .L208
    cmp w1, #0x207
    b.eq .L208
    cmp w1, #0x20b
    b.eq .L208
    cmp w1, #0x20c
    b.eq .L208
    cmp w1, #0x209
    b.eq .L20a
    cmp w1, #0x218
    b.eq .L219
    cmp w1, #0x21c
    b.eq .L219
    cmp w1, #0x210
    b.eq .L211
    b .Lret_use
.L208:
    mov w2, #0x208
    b .Lret_use
.L20a:
    mov w2, #0x20a
    b .Lret_use
.L219:
    mov w2, #0x219
    b .Lret_use
.L211:
    mov w2, #0x211
.Lret_use:
    mov w0, w2
    ldp x29, x30, [sp], #16
    ret
.Lret_stock:
    mov w0, w1
    ldp x29, x30, [sp], #16
    ret
.size hn48_gate, .-hn48_gate