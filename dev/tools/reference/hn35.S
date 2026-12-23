.arch armv8-a
.text
.equ G_MODE, 0xA03D9D218
.equ G_QTYPE, 0xA04A81248
.equ FREE_ALL, 0xA02934990
.equ FREE_BUF, 0xA0293499C
.equ PENDING, 0xA03D9C640
.equ FLAGS, 0xA03D984C8
.equ ORIG_SELECT, 0x40F88AFC
.equ FREE_FRAMES, 0x40F9AEB4
keep_going:
    ldr x8, =G_MODE
    ldr w8, [x8]
    cmp w8, #6
    b.eq 1f
    cmp w8, #3
    b.ne 2f
1:
    ldr x8, =G_QTYPE
    ldr w8, [x8]
    cmp w8, #0
    b.eq 3f
    cmp w8, #1
    b.eq 3f
2:
    mov w0, #0
    ret
3:
    mov w0, #1
    ret

.global hn35_k
hn35_k:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    bl keep_going
    cbz w0, .Lk_orig
    ldr x9, =PENDING
    ldr w9, [x9]
    ldr x10, =FREE_BUF
    ldr w10, [x10]
    cmp w10, w9
    b.gt .Lk_orig
    add w0, w9, #1
    b .Lk_ret
.Lk_orig:
    ldr x9, =FREE_FRAMES
    blr x9
.Lk_ret:
    ldp x29, x30, [sp], #16
    ret

.global hn35_f2
hn35_f2:
    stp x29, x30, [sp, #-32]!
    str x19, [sp, #16]
    str x20, [sp, #24]
    mov x29, sp
    mov w19, w0
    mov w20, w1
    bl keep_going
    cbz w0, .Lf2_orig
    ldr x8, =FREE_ALL
    ldr w8, [x8]
    ldr x9, =PENDING
    ldr w9, [x9]
    cmp w8, w9
    b.le .Lf2_skip
    ldr x10, =FLAGS
    ldr x10, [x10]
    cbz x10, .Lf2_orig
    ldr x10, [x10, #0x20]
    cbz x10, .Lf2_orig
    mov w0, #0x53
    blr x10
    tbz w0, #0, .Lf2_orig
.Lf2_skip:
    mov w0, #1
    b .Lf2_ret
.Lf2_orig:
    mov w0, w19
    mov w1, w20
    ldr x9, =ORIG_SELECT
    ldr x19, [sp, #16]
    ldr x20, [sp, #24]
    ldp x29, x30, [sp], #32
    br x9
.Lf2_ret:
    ldr x19, [sp, #16]
    ldr x20, [sp, #24]
    ldp x29, x30, [sp], #32
    ret

.global hn35_q
hn35_q:
    stp x29, x30, [sp, #-32]!
    str x20, [sp, #16]
    mov x29, sp
    blr x8
    mov w20, w0
    bl keep_going
    cbz w0, .Lq_ret
    mov w20, #0
.Lq_ret:
    mov w0, w20
    ldr x20, [sp, #16]
    ldp x29, x30, [sp], #32
    ret

.ltorg