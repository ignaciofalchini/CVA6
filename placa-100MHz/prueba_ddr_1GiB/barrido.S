.option norvc
.option norelax

.equ START,      0x80001000
.equ LIMIT,      0xbfffe000
.equ CONFIG,     0xbfffe000
.equ MAILBOX,    0xbffff000
.equ BLOCK_SIZE, 0x00100000
.equ PATTERN,    0x55aa55aa55aa55aa
.equ MAGIC,      0x4444523147494231

// Buzón de 16 u64. Los offsets coinciden con analizar.py.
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
    li s3, PATTERN
    xor s3, s3, t0
    li s1, START
    li s2, LIMIT
    li s7, BLOCK_SIZE
    li s4, 1
    li s6, 0
    csrr t1, 0x7c1
    sd t1, 80(s0)
    bnez t1, cache_enabled
    csrr s8, mcycle

// Pasadas 1 y 2: escribir A en toda la zona, luego comprobarla.
// Pasadas 3 y 4: hacer lo mismo con el complemento de A.
phase:
    mv t0, s1
    neg t2, s7
    and t2, t0, t2
    add t2, t2, s7
    li s5, 0
    slli t3, s4, 16
    sd t3, 24(s0)
block:
    bltu t2, s2, choose_operation
    mv t2, s2
choose_operation:
    andi t3, s4, 1
    beqz t3, verify_word
write_word:
    xor t1, t0, s3
    sd t1, 0(t0)
    addi t0, t0, 8
    bne t0, t2, write_word
    j block_done

verify_word:
    xor t1, t0, s3
    ld t3, 0(t0)
    bne t1, t3, mismatch
next_word:
    addi t0, t0, 8
    bne t0, t2, verify_word
    j block_done
mismatch:
    bnez s6, count_error
    sd t0, 48(s0)
    sd t1, 56(s0)
    sd t3, 64(s0)
    sd s4, 72(s0)
count_error:
    addi s6, s6, 1
    j next_word

block_done:
    fence iorw, iorw
    addi s5, s5, 1
    slli t3, s4, 16
    or t3, t3, s5
    sd t3, 24(s0)
    sd s6, 32(s0)
    add t2, t2, s7
    bltu t0, s2, block

    slli t3, s4, 3
    add t3, t3, s0
    sd s5, 88(t3)
    li t3, 2
    bne s4, t3, advance_phase
    not s3, s3
advance_phase:
    addi s4, s4, 1
    li t3, 5
    bltu s4, t3, phase

    csrr t0, mcycle
    sub t0, t0, s8
    sd t0, 88(s0)
    csrr t1, 0x7c1
    sd t1, 80(s0)
    bnez t1, cache_enabled
    li t3, 1
    beqz s6, publish
    li t3, -1
    j publish

cache_enabled:
    li t3, -3
    j publish

.balign 4
trap:
    csrr t0, mepc
    csrr t1, mcause
    csrr t2, mtval
    sd t0, 48(s0)
    sd t1, 56(s0)
    sd t2, 64(s0)
    li t3, -2
publish:
    fence iorw, iorw
    sd t3, 16(s0)
    fence iorw, iorw
halt:
    j halt
