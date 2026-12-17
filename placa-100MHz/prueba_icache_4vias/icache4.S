.option norvc
.option norelax

.equ MAILBOX,         0xbffff000
.equ CONFIG,          0xbfffe000
.equ MAGIC,           0x4943414348453034  // "ICACHE04"
.equ SET_COUNT,       64
.equ WARM_SWEEPS,     1024
.equ WAY_STRIDE,      4096
.equ LINE_SIZE,       16

// Buzón de u64: magic, nonce, modo, estado, fase, PC, esperado, observado,
// CSR I, misses en frío, misses en caliente, vueltas completas, ciclos en caliente.
.section .text.start,"ax"
.global _start
_start:
  csrwi mie, 0
  csrci mstatus, 8
  li s0, MAILBOX
  la t0, trap
  csrw mtvec, t0

  // Identificar la corrida antes de configurar la caché y la PMU.
  li t0, CONFIG
  ld s1, 0(t0)
  ld t1, 8(t0)
  li t2, MAGIC
  sd t2, 0(s0)
  sd t1, 8(s0)
  sd s1, 16(s0)
  li t0, 1
  sd t0, 32(s0)
  li s2, 0
  li s6, 0

  li t0, 2
  bgeu s1, t0, bad_mode
  csrwi 0x7c1, 0
  csrw 0x7c0, s1
  fence.i

  csrr t1, 0x7c0
  sd t1, 64(s0)
  mv t2, s1
  li t0, 0x7c0
  bne t1, t2, fail

  csrwi 0x323, 1                  // mhpmevent3 = miss de I-cache en este CVA6
  csrwi 0x320, 0                  // mcountinhibit
  csrr t1, 0x323
  li t2, 1
  li t0, 0x323
  bne t1, t2, fail

  la s3, probe_page0
  li s4, WAY_STRIDE
  li s7, SET_COUNT
  li s10, WARM_SWEEPS
  fence.i

  li t0, 2
  sd t0, 32(s0)
  csrr s8, 0xb03
  jal s5, sweep
  csrr t0, 0xb03
  sub t0, t0, s8
  sd t0, 72(s0)

  // Medir todas las vueltas calientes después de la pasada inicial.
  li t0, 3
  sd t0, 32(s0)
  csrr s8, 0xb03
  csrr s9, mcycle
warm:
  addi s2, s2, 1
  jal s5, sweep
  addi s6, s6, 1
  bltu s6, s10, warm
  csrr t1, mcycle
  csrr t0, 0xb03
  sub t0, t0, s8
  sub t1, t1, s9
  sd t0, 80(s0)
  sd t1, 96(s0)
  sd s6, 88(s0)
  li t0, 4
  sd t0, 32(s0)
  li t3, 1
  j publish

// Para cada conjunto, probar una línea de cada página antes de avanzar.
// t0 = dirección de rutina, t2 = firma esperada, t3 = conjunto relativo.
// s2 cambia en cada vuelta para ejercitar también los operandos.
.balign 4
sweep:
  li t3, 0
next_set:
  slli t4, t3, 4
  add t0, s3, t4
  slli t2, t3, 5
  slli t5, s2, 1
  add t2, t2, t5
  li t4, 4
next_page:
  addi t2, t2, 11
  mv a0, s2
  jalr ra, 0(t0)
  mv t1, a0
  bne t1, t2, fail
  add t0, t0, s4
  addi t4, t4, -1
  bnez t4, next_page
  addi t3, t3, 1
  bltu t3, s7, next_set
  jalr zero, 0(s5)

bad_mode:
  li t0, CONFIG
  li t2, 1
  mv t1, s1
fail:
  sd t0, 40(s0)
  sd t2, 48(s0)
  sd t1, 56(s0)
  sd s6, 88(s0)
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

// Cada rutina ocupa y ejecuta una línea entera. Para la misma línea,
// las cuatro páginas comparten índice de caché y tienen etiquetas distintas.
// Firma esperada = 2 * entrada + 32 * línea + 11 * página (páginas 1..4).
.macro probe_table index, page_signature
  .section .probe\index,"ax"
  .balign LINE_SIZE
  .global probe_page\index
probe_page\index:
  .set line, 0
  .rept SET_COUNT
    addi a0, a0, (line * LINE_SIZE + \page_signature * 5)
    slli a0, a0, 1
    addi a0, a0, \page_signature
    ret
    .set line, line + 1
  .endr
.endm

probe_table 0, 1
probe_table 1, 2
probe_table 2, 3
probe_table 3, 4
