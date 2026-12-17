.option norvc
.option norelax

.equ DATA,         0x80100000
.equ DATA_END,     0x80110000
.equ CONFIG,       0xbfffe000
.equ MAILBOX,      0xbffff000
.equ MAGIC,        0x4443414348453031
.equ WARM_PASSES,  128

// Buzón de 16 u64, en el orden que usa analizar.py.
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
    ld s4, 0(t0)
    ld t1, 8(t0)
    li t2, MAGIC
    sd t2, 0(s0)
    sd t1, 8(s0)
    sd s4, 16(s0)
    li s6, 1
    sd s6, 32(s0)
    li t2, 1
    beq s4, t2, valid_mode
    li t2, 3
    mv t1, s4
    bne s4, t2, fail

valid_mode:
    li s1, DATA
    li s2, DATA_END
    li s3, 0x55aa55aa55aa55aa
    ld t1, 8(t0)
    xor s3, s3, t1
    mv t0, s1
init:
    xor t1, t0, s3
    sd t1, 0(t0)
    addi t0, t0, 8
    bne t0, s2, init
    fence iorw, iorw

    srli s10, s4, 1
    csrw 0x7c1, s10
    csrr t1, 0x7c0
    sd t1, 64(s0)
    li t2, 1
    li t0, 0x7c0
    bne t1, t2, fail
    csrr t1, 0x7c1
    mv t2, s10
    li t0, 0x7c1
    bne t1, t2, fail
    csrwi 0x324, 2                 // mhpmevent4, misses de D-cache
    csrwi 0x320, 0                 // mcountinhibit
    csrr t1, 0x324
    li t2, 2
    li t0, 0x324
    bne t1, t2, fail

    li s6, 2
    sd s6, 32(s0)
    csrr s9, 0xb04
    csrr s8, mcycle
    jal ra, read_4k
    csrr t3, mcycle
    csrr t4, 0xb04
    sub t3, t3, s8
    sub t4, t4, s9
    sd t3, 80(s0)
    sd t4, 88(s0)
    mv s7, t1
    sd s7, 120(s0)

    li s6, 3
    sd s6, 32(s0)
    li s5, WARM_PASSES
    csrr s9, 0xb04
    csrr s8, mcycle
warm:
    jal ra, read_4k
    mv t2, s7
    bne t1, t2, fail
    addi s5, s5, -1
    bnez s5, warm
    csrr t3, mcycle
    csrr t4, 0xb04
    sub t3, t3, s8
    sub t4, t4, s9
    sd t3, 96(s0)
    sd t4, 104(s0)

    // Medir las escrituras de 64 KiB hasta drenar el búfer WT.
    li s6, 4
    sd s6, 32(s0)
    mv t0, s1
    fence iorw, iorw
    csrr s8, mcycle
write_words:
    xor t1, t0, s3
    not t1, t1
    sd t1, 0(t0)
    addi t0, t0, 8
    bne t0, s2, write_words
    fence iorw, iorw
    csrr t3, mcycle
    sub t3, t3, s8
    sd t3, 112(s0)

    // Una escritura parcial por cada carril, en ocho palabras distintas.
    // Usar el byte original, diferente del byte invertido por write_words.
    mv t0, s1
    li t3, 0
    li t4, 8
write_bytes:
    xor t1, t0, s3
    slli t5, t3, 3
    srl t1, t1, t5
    add t5, t0, t3
    sb t1, 0(t5)
    addi t0, t0, 8
    addi t3, t3, 1
    bne t3, t4, write_bytes
    fence iorw, iorw

    li s6, 5
    sd s6, 32(s0)
    mv t0, s1
    li t3, 0
    li t4, 8
    li t5, 255
verify:
    xor t2, t0, s3
    not t2, t2
    bgeu t3, t4, verify_word
    slli t6, t3, 3
    sll t6, t5, t6
    xor t2, t2, t6
verify_word:
    ld t1, 0(t0)
    bne t1, t2, fail
    addi t0, t0, 8
    addi t3, t3, 1
    bne t0, s2, verify

    // Mantener el modo solicitado durante la lectura posterior por JTAG.
    csrr t1, 0x7c1
    sd t1, 72(s0)
    mv t2, s10
    li t0, 0x7c1
    bne t1, t2, fail
    li s6, 6
    sd s6, 32(s0)
    li t3, 1
    j publish

read_4k:
    mv t0, s1
    lui t4, 1
    add t4, t0, t4
    li t1, 0
read_word:
    ld t2, 0(t0)
    add t1, t1, t2
    addi t0, t0, 8
    bne t0, t4, read_word
    ret

fail:
    sd t0, 40(s0)
    sd t2, 48(s0)
    sd t1, 56(s0)
    li t3, -1
    j publish

.balign 4
trap:
    csrr t0, mepc
    csrr t1, mcause
    csrr t2, mtval
    sd t0, 40(s0)
    sd t1, 48(s0)
    sd t2, 56(s0)
    li t3, -2

publish:
    fence iorw, iorw
    sd t3, 24(s0)
    fence iorw, iorw
halt:
    j halt
