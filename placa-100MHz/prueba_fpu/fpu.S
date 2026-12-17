.option norvc
.option norelax

.equ MAILBOX, 0xbffff000
.equ CONFIG,  0xbfffe000
.equ MAGIC,   0x4650555445535431

.macro LOAD_S freg, bits
    li t0, \bits
    fmv.w.x \freg, t0
.endm

.macro LOAD_D freg, bits
    li t0, \bits
    fmv.d.x \freg, t0
.endm

// Guardar los bits del resultado y los cinco flags de RISC-V.
.set cases, 0
.macro SAVE width
    .if \width == 32
        fmv.x.w t2, f3
        slli t2, t2, 32
        srli t2, t2, 32
    .elseif \width == 64
        fmv.x.d t2, f3
    .endif
    frflags t3
    sd t2, 0(s1)
    sd t3, 8(s1)
    addi s1, s1, 16
    .set cases, cases + 1
.endm

.section .text.init,"ax"
.global _start
_start:
    csrwi mie, 0
    csrci mstatus, 8
    li s0, MAILBOX
    la t0, trap
    csrw mtvec, t0
    csrwi 0x7c1, 0
    csrwi 0x7c0, 1
    fence.i
    li t0, CONFIG
    ld t0, 8(t0)
    sd t0, 8(s0)
    li t1, MAGIC
    sd t1, 0(s0)
    li t0, 0x6000
    csrs mstatus, t0                  // FS=Dirty habilita el estado de punto flotante.
    csrwi fcsr, 0
    addi s1, s0, 64

    // 1. FCVT.S.W -37
    fsflags zero
    li t0, -37
    fcvt.s.w f3, t0, rne
    SAVE 32

    // 2. FCVT.S.W 16777217, RNE
    fsflags zero
    li t0, 16777217
    fcvt.s.w f3, t0, rne
    SAVE 32

    // 3. FCVT.S.WU 4294967295, RNE
    fsflags zero
    li t0, 0xffffffff
    fcvt.s.wu f3, t0, rne
    SAVE 32

    // 4. FCVT.D.L 9007199254740993, RNE
    fsflags zero
    li t0, 9007199254740993
    fcvt.d.l f3, t0, rne
    SAVE 64

    // 5. FCVT.D.WU 4294967295
    fsflags zero
    li t0, 0xffffffff
    fcvt.d.wu f3, t0
    SAVE 64

    // 6. FCVT.D.S -1.5
    fsflags zero
    LOAD_S f0, 0xbfc00000
    fcvt.d.s f3, f0
    SAVE 64

    // 7. FCVT.S.D 1+2^-24, RNE
    fsflags zero
    LOAD_D f0, 0x3ff0000010000000
    fcvt.s.d f3, f0, rne
    SAVE 32

    // 8. FCVT.S.D 1+2^-24, RUP
    fsflags zero
    LOAD_D f0, 0x3ff0000010000000
    fcvt.s.d f3, f0, rup
    SAVE 32

    // 9. FCVT.W.S 2.5, RNE
    fsflags zero
    LOAD_S f0, 0x40200000
    fcvt.w.s t2, f0, rne
    SAVE 0

    // 10. FCVT.W.S -3.75, RTZ
    fsflags zero
    LOAD_S f0, 0xc0700000
    fcvt.w.s t2, f0, rtz
    SAVE 0

    // 11. FCVT.WU.D -1, RNE
    fsflags zero
    LOAD_D f0, 0xbff0000000000000
    fcvt.wu.d t2, f0, rne
    SAVE 0

    // 12. FCVT.L.D -7, RTZ
    fsflags zero
    LOAD_D f0, 0xc01c000000000000
    fcvt.l.d t2, f0, rtz
    SAVE 0

    // 13. FCVT.W.S +inf, RNE
    fsflags zero
    LOAD_S f0, 0x7f800000
    fcvt.w.s t2, f0, rne
    SAVE 0

    // 14. FCVT.WU.S 2147483648, RNE
    fsflags zero
    LOAD_S f0, 0x4f000000
    fcvt.wu.s t2, f0, rne
    SAVE 0

    // 15. FMADD.S 1.5*2+0.25
    fsflags zero
    LOAD_S f0, 0x3fc00000
    LOAD_S f1, 0x40000000
    LOAD_S f2, 0x3e800000
    fmadd.s f3, f0, f1, f2, rne
    SAVE 32

    // 16. FMADD.D (-3)*0.5+2
    fsflags zero
    LOAD_D f0, 0xc008000000000000
    LOAD_D f1, 0x3fe0000000000000
    LOAD_D f2, 0x4000000000000000
    fmadd.d f3, f0, f1, f2, rne
    SAVE 64

    // 17. FMSUB.S 2*3-1.25
    fsflags zero
    LOAD_S f0, 0x40000000
    LOAD_S f1, 0x40400000
    LOAD_S f2, 0x3fa00000
    fmsub.s f3, f0, f1, f2, rne
    SAVE 32

    // 18. FMSUB.D (-2)*3-0.5
    fsflags zero
    LOAD_D f0, 0xc000000000000000
    LOAD_D f1, 0x4008000000000000
    LOAD_D f2, 0x3fe0000000000000
    fmsub.d f3, f0, f1, f2, rne
    SAVE 64

    // 19. FNMSUB.D -(2*3)+7
    fsflags zero
    LOAD_D f0, 0x4000000000000000
    LOAD_D f1, 0x4008000000000000
    LOAD_D f2, 0x401c000000000000
    fnmsub.d f3, f0, f1, f2, rne
    SAVE 64

    // 20. FNMADD.S -(1.5*2)-1
    fsflags zero
    LOAD_S f0, 0x3fc00000
    LOAD_S f1, 0x40000000
    LOAD_S f2, 0x3f800000
    fnmadd.s f3, f0, f1, f2, rne
    SAVE 32

    // 21. FMADD.S (1+2^-23)*(1-2^-23)-1
    fsflags zero
    LOAD_S f0, 0x3f800001
    LOAD_S f1, 0x3f7ffffe
    LOAD_S f2, 0xbf800000
    fmadd.s f3, f0, f1, f2, rne
    SAVE 32

    // 22. FMADD.D (1+2^-52)*(1-2^-52)-1
    fsflags zero
    LOAD_D f0, 0x3ff0000000000001
    LOAD_D f1, 0x3feffffffffffffe
    LOAD_D f2, 0xbff0000000000000
    fmadd.d f3, f0, f1, f2, rne
    SAVE 64

    // 23. FMADD.S inf*0+1
    fsflags zero
    LOAD_S f0, 0x7f800000
    LOAD_S f1, 0
    LOAD_S f2, 0x3f800000
    fmadd.s f3, f0, f1, f2, rne
    SAVE 32

    // 24. FMADD.D inf*0+1
    fsflags zero
    LOAD_D f0, 0x7ff0000000000000
    LOAD_D f1, 0
    LOAD_D f2, 0x3ff0000000000000
    fmadd.d f3, f0, f1, f2, rne
    SAVE 64

    // 25. Producto escalar simple [1,2,-3,4]·[0.5,-1.5,4,2]
    fsflags zero
    LOAD_S f3, 0
    LOAD_S f0, 0x3f800000
    LOAD_S f1, 0x3f000000
    fmadd.s f3, f0, f1, f3, rne
    LOAD_S f0, 0x40000000
    LOAD_S f1, 0xbfc00000
    fmadd.s f3, f0, f1, f3, rne
    LOAD_S f0, 0xc0400000
    LOAD_S f1, 0x40800000
    fmadd.s f3, f0, f1, f3, rne
    LOAD_S f0, 0x40800000
    LOAD_S f1, 0x40000000
    fmadd.s f3, f0, f1, f3, rne
    SAVE 32

    li t0, cases
    sd t0, 24(s0)
    li t3, 1
    j publish

.balign 4
trap:
    csrr t0, mepc
    csrr t1, mcause
    csrr t2, mtval
    sd t0, 32(s0)
    sd t1, 40(s0)
    sd t2, 48(s0)
    li t3, -2
publish:
    fence iorw, iorw
    sd t3, 16(s0)
    fence iorw, iorw
halt:
    j halt
