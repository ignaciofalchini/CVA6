// Prueba dirigida; no es un benchmark de rendimiento ni validación exhaustiva.
// RV64, M-mode, sin stack, interrupciones, MMU, UART, libc ni FPU.
.option norvc
.option norelax
.section .text.init,"ax"
.global _start
.macro WAIT
  li a4, 1024
991: addi a4, a4, -1
  bnez a4, 991b
.endm
.macro START
  csrr t3, mcycle
  csrr t4, 0xb03
  csrr t5, 0xb04
  csrr t6, minstret
.endm
// Registro: ciclos, instrucciones, misses I, misses D, checksum (5 x u64).
.macro END
  csrr a3, minstret
  csrr a2, 0xb04
  csrr a1, 0xb03
  csrr a0, mcycle
  sub a0, a0, t3
  sub a1, a1, t4
  sub a2, a2, t5
  sub a3, a3, t6
  sd a0, 0(s6)
  sd a3, 8(s6)
  sd a1, 16(s6)
  sd a2, 24(s6)
  sd t1, 32(s6)
  addi s6, s6, 40
.endm
_start:
  csrwi mie, 0
  csrci mstatus, 8
  la t0, trap
  csrw mtvec, t0
  csrwi 0x7c1, 0
  csrwi 0x7c0, 0
  fence iorw, iorw
  WAIT
  li s0, 0xbffff000
  li s1, 0x80100000
  li s2, 0x80110000
  li s3, 0x55aa55aa55aa55aa
  li t0, 0xbfffe000
  ld s4, 0(t0)                  // modo solicitado (bits I=1, D=2)
  ld s5, 8(t0)                  // identificador de esta corrida
  mv t0, s0
  addi t2, s0, 512
0: sd zero, 0(t0)
  addi t0, t0, 8
  bne t0, t2, 0b
  li t1, 0x4341434845543031
  sd t1, 0(s0)
  sd s5, 8(s0)
  sd s4, 16(s0)
  li s7, 1
  sd s7, 32(s0)
  li t2, 4
  bgeu s4, t2, fail_mode
  andi t0, s4, 1
  csrw 0x7c0, t0
  fence.i
  WAIT
  // Inicialización fuera de D-cache, antes de habilitarla.
  mv t0, s1
1: xor t1, t0, s3
  sd t1, 0(t0)
  addi t0, t0, 8
  bne t0, s2, 1b
  fence iorw, iorw
  srli t0, s4, 1
  csrw 0x7c1, t0
  WAIT
  csrr t0, 0x7c0
  sd t0, 64(s0)
  andi t2, s4, 1
  bne t0, t2, fail_csr
  csrr t0, 0x7c1
  sd t0, 72(s0)
  srli t2, s4, 1
  bne t0, t2, fail_csr
  // HPM: evento 1 I-miss y evento 2 D-miss según perf_counters.sv.
  csrwi 0x323, 1
  csrwi 0x324, 2
  csrwi 0x320, 0
  addi s6, s0, 128
  li s7, 2
  sd s7, 32(s0)
  fence.i
  li t1, 0
  START
  jal ra, i_kernel
  END
  li t2, 512
  bne t1, t2, fail_value
  .global i_warm
i_warm:
  li t1, 0
  START
  jal ra, i_kernel
  END
  li t2, 512
  bne t1, t2, fail_value
  li s7, 3
  sd s7, 32(s0)
  mv t0, s1
  li a4, 512
  li t1, 0
  START
2: ld t2, 0(t0)
  add t1, t1, t2
  addi t0, t0, 8
  addi a4, a4, -1
  bnez a4, 2b
  END
  li t2, CHECKSUM_REFERENCE    // actualizado por build.py desde el modelo de referencia
  bne t1, t2, fail_value
  .global d_warm
d_warm:
  mv t0, s1
  li a4, 512
  li t1, 0
  START
3: ld t2, 0(t0)
  add t1, t1, t2
  addi t0, t0, 8
  addi a4, a4, -1
  bnez a4, 3b
  END
  li t2, CHECKSUM_REFERENCE
  bne t1, t2, fail_value
  // Recorrido mayor que D-cache (64 KiB > 32 KiB), con comparaciones por palabra.
  li s7, 4
  sd s7, 32(s0)
  mv t0, s1
4: xor t2, t0, s3
  ld t1, 0(t0)
  bne t1, t2, fail_value
  not t2, t2
  sd t2, 0(t0)
  addi t0, t0, 8
  bne t0, s2, 4b
  fence iorw, iorw
  mv t0, s1
5: xor t2, t0, s3
  not t2, t2
  ld t1, 0(t0)
  bne t1, t2, fail_value
  addi t0, t0, 8
  bne t0, s2, 5b
  // Escritura de byte y extensión de signo; restaura el patrón al finalizar.
  li s7, 5
  sd s7, 32(s0)
  mv t0, s1
  li t1, 128
  sb t1, 3(t0)
  lbu t1, 3(t0)
  li t2, 128
  bne t1, t2, fail_value
  lb t1, 3(t0)
  li t2, -128
  bne t1, t2, fail_value
  xor t2, t0, s3
  not t2, t2
  sd t2, 0(t0)
  // Sincronización D->I: ejecutar, modificar una instrucción, fence.i, ejecutar.
  li s7, 6
  sd s7, 32(s0)
  jal ra, mutable_code
  mv t1, a0
  li t2, 1
  bne t1, t2, fail_value
  la t0, mutable_code
  li t1, 0x00200513           // addi a0,zero,2
  sw t1, 0(t0)
  fence iorw, iorw
  fence.i
  jal ra, mutable_code
  mv t1, a0
  li t2, 2
  bne t1, t2, fail_value
  // Lectura externa a D-cache: verifica que WT haya propagado las escrituras.
  fence iorw, iorw
  csrwi 0x7c1, 0
  WAIT
  fence iorw, iorw
  li s7, 7
  sd s7, 32(s0)
  mv t0, s1
6: xor t2, t0, s3
  not t2, t2
  ld t1, 0(t0)
  bne t1, t2, fail_value
  addi t0, t0, 8
  bne t0, s2, 6b
  li s7, 8
  sd s7, 32(s0)
  fence iorw, iorw
  li t1, 1
  sd t1, 24(s0)              // publicación final, D-cache deshabilitada
  fence iorw, iorw
.global done
 done: j done
fail_mode:
  mv t0, s4
  li t1, -1
  li t2, 3
  j fail_value
fail_csr:
  mv t1, t0
fail_value:
  csrwi 0x7c1, 0
  WAIT
  fence iorw, iorw
  sd t0, 40(s0)
  sd t2, 48(s0)
  sd t1, 56(s0)
  sd s7, 32(s0)
  li t1, -1
  sd t1, 24(s0)
  fence iorw, iorw
fail_halt: j fail_halt
trap:
  csrwi 0x7c1, 0
  fence iorw, iorw
  li s0, 0xbffff000
  csrr t0, mepc
  csrr t1, mcause
  csrr t2, mtval
  sd t0, 40(s0)
  sd t1, 48(s0)
  sd t2, 56(s0)
  li t0, -2
  sd t0, 24(s0)
  fence iorw, iorw
trap_halt: j trap_halt
.balign 64
.global i_kernel
 i_kernel:
.rept 512
  addi t1, t1, 1
.endr
  ret
.balign 64
mutable_code:
  addi a0, zero, 1
  ret
