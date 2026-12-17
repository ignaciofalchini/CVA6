.option norvc                          // Usar instrucciones de 32 bits, sin la extensión comprimida C.
.option norelax                        // Mantener las secuencias de instrucciones al enlazar.

.equ CONFIG,       0xbfffe000          // XSDB deja acá el modo y el identificador de la corrida (nonce).
.equ MAILBOX,      0xbffff000          // El CVA6 publica acá el estado, los ciclos y los fallos de caché.
.equ MAGIC,        0x4d41544d554c3031  // Firma que identifica este programa ante analizar.py.
.equ OUTPUT,       0x80100000          // Base de las seis matrices C en DDR, vista desde el CVA6.
.equ N,            64
.equ ROW_BYTES,    N * 4               // Cada FP32 ocupa 4 bytes. Una fila ocupa 64 × 4 = 256 bytes.
.equ MATRIX_BYTES, N * ROW_BYTES       // Una matriz ocupa 64 filas × 256 bytes = 16 KiB.
.equ RUNS,         6                   // Primera ejecución y cinco repeticiones con las mismas A y B.

// Buzón: cabecera de 12 u64, seguida de 6 pares (ciclos, misses).
.section .text.init,"ax"
.global _start
_start:                                // La BootROM salta a esta etiqueta en 0x80000000.
    csrwi mie, 0                       // Deshabilitar las fuentes de interrupción de máquina.
    csrci mstatus, 8                   // Limpiar el bit MIE de mstatus.
    li s0, MAILBOX                     // s0 conserva la dirección base del buzón durante toda la prueba.
    la t0, trap
    csrw mtvec, t0                     // Ante una excepción, saltar a trap para registrar la causa.
    csrwi 0x7c1, 0                     // D-cache apagada durante la preparación.
    csrwi 0x7c0, 1                     // I-cache encendida en ambos modos.
    fence.i                            // Sincronizar la búsqueda de instrucciones.

    li t0, CONFIG
    ld s4, 0(t0)                       // ld lee 8 bytes. s4 guarda el modo elegido desde XSDB.
    ld t1, 8(t0)                       // El nonce ocupa los 8 bytes siguientes al modo.
    sd t1, 8(s0)                       // Copiarlo al buzón para distinguir esta corrida de las anteriores.
    li t1, MAGIC
    sd t1, 0(s0)
    sd s4, 16(s0)

    li t0, 1                           // Solo aceptamos modo 1 (I-cache) o modo 3 (ambas cachés).
    beq s4, t0, setup
    li t0, 3
    bne s4, t0, bad_setup
setup:
    li t0, 0x6000
    csrs mstatus, t0                   // Activar el estado de punto flotante mediante los bits FS.
    csrwi fcsr, 0                      // Limpiar las banderas de excepción antes del cálculo.

    li s3, OUTPUT                      // s3 apunta al comienzo de la salida de la corrida actual.
    li t0, (MATRIX_BYTES * RUNS)
    add t0, s3, t0                     // t0 marca el primer byte posterior a las seis matrices C.
    mv t1, s3
    li t2, -1
poison:                                // Llenar las salidas con bits a uno para detectar celdas sin escribir.
    sd t2, 0(t1)                       // sd escribe 8 bytes por vez, el espacio de dos FP32.
    addi t1, t1, 8
    bne t1, t0, poison
    fence iorw, iorw

    srli s10, s4, 1                    // Extraer el bit de D-cache: modo 1 → 0, modo 3 → 1.
    csrw 0x7c1, s10                    // Aplicar la selección al registro de control de la D-cache.
    csrr t1, 0x7c0                     // Releer ambos CSR y comprobar que se aplicó el modo pedido.
    sd t1, 32(s0)
    li t0, 1
    bne t1, t0, bad_setup
    csrr t1, 0x7c1
    sd t1, 40(s0)
    bne t1, s10, bad_setup
    csrwi 0x324, 2                     // Configurar el evento 2 (fallos de D-cache) en mhpmevent4.
    csrwi 0x320, 0                     // Permitir el avance de los contadores (mcountinhibit = 0).
    csrr t1, 0x324
    li t0, 2
    bne t1, t0, bad_setup

    la s1, matrix_a                    // s1 y s2 conservan las bases de A y B para las seis llamadas.
    la s2, matrix_b
    li s5, RUNS
    addi s6, s0, 96                    // La cabecera ocupa 96 bytes. Después van los pares de contadores.
    li s11, MATRIX_BYTES
next_run:                              // Restaurar los punteros porque matmul avanza por las matrices.
    mv a0, s1
    mv a1, s2
    mv a2, s3
    fence iorw, iorw
    csrr s8, 0xb04                     // Guardar el contador inicial de fallos de D-cache.
    csrr s7, mcycle                    // Inicio del intervalo de ciclos medido.
    jal ra, matmul                     // Llamar a matmul. ra guarda la dirección de retorno.
    fence iorw, iorw               // Incluir la finalización de las escrituras.
    csrr t0, mcycle                    // Fin del intervalo, incluida la barrera de escrituras.
    csrr t1, 0xb04
    sub t0, t0, s7                     // Ciclos consumidos = lectura final − lectura inicial.
    sub t1, t1, s8                     // Fallos de D-cache durante esta ejecución.
    sd t0, 0(s6)
    sd t1, 8(s6)
    addi s6, s6, 16                    // Cada par (ciclos, fallos) ocupa 16 bytes en el buzón.
    add s3, s3, s11                    // Avanzar 16 KiB para conservar la salida anterior.
    addi s5, s5, -1
    bnez s5, next_run

    li t0, RUNS
    sd t0, 48(s0)
    frflags t1                         // Leer las banderas acumuladas de la FPU. Esperamos cero.
    sd t1, 80(s0)
    csrr t1, 0x7c1
    sd t1, 40(s0)
    bne t1, s10, bad_setup
    li t3, 1                           // Estado 1: terminó el cálculo. La PC aún debe verificar los datos.
    j publish

// C[i,j] = suma de A[i,k] × B[k,j]. Las tres matrices se guardan por filas.
matmul:                                // Entrada: a0 apunta a A, a1 a B y a2 a la salida C.
    li a3, N                           // a3 cuenta las filas de A que faltan (índice i).
    li a4, ROW_BYTES                   // a4 = 256 bytes, distancia entre dos filas consecutivas.
row:                                   // Por cada fila de A, recorrer todas las columnas de B.
    mv t0, a1                          // t0 vuelve al principio de B, es decir, a B[0,0].
    li a5, N                           // a5 cuenta las columnas restantes (índice j).
col:                                   // Preparar el producto escalar que dará una sola celda C[i,j].
    mv t1, a0                          // t1 apunta al primer elemento de la fila de A, A[i,0].
    mv t2, t0                          // t2 apunta al primer elemento de la columna de B, B[0,j].
    li t3, N                           // t3 cuenta los 64 términos restantes (índice k).
    fmv.w.x ft0, zero                  // Inicializar ft0 en +0.0 una sola vez por celda.
dot:                                   // Repetir desde acá sin borrar el acumulador ft0.
    flw ft1, 0(t1)                     // FLW lee 4 bytes FP32 en t1 + 0. ft1 recibe A[i,k].
    flw ft2, 0(t2)                     // ft2 recibe B[k,j]. El 0 es el desplazamiento en bytes.
    fmadd.s ft0, ft1, ft2, ft0, rne    // ft0 = ft1 × ft2 + ft0. Un redondeo al más cercano, empate al par.
    addi t1, t1, 4                     // A: avanzar 4 bytes hacia la derecha, a la siguiente columna.
    add t2, t2, a4                     // B: bajar una fila (+256 bytes) en la misma columna.
    addi t3, t3, -1                    // Ya procesamos un término del producto escalar.
    bnez t3, dot                       // Si quedan términos, volver a dot con la suma parcial en ft0.
    fsw ft0, 0(a2)                     // FSW guarda los 4 bytes de ft0 en C[i,j]. Para C[0,0] da 60.0.
    addi a2, a2, 4                     // a2 apunta a la próxima celda de C.
    addi t0, t0, 4                     // t0 avanza a la cabecera de la siguiente columna de B.
    addi a5, a5, -1
    bnez a5, col                       // Si quedan columnas, reutilizar la misma fila de A.
    add a0, a0, a4                     // Terminamos una fila de C. Avanzar a la siguiente fila de A.
    addi a3, a3, -1
    bnez a3, row                       // Si quedan filas, empezar otra vez por la columna 0 de B.
    ret                                // Volver al código que mide los ciclos.

bad_setup:
    li t3, -3                          // Estado −3: modo, cachés o contador mal configurados.
    j publish
.balign 4
trap:
    csrr t0, mepc                      // Dirección de la instrucción que provocó la excepción.
    csrr t1, mcause                    // Código de causa de la excepción.
    csrr t2, mtval                     // Dato adicional, por ejemplo la dirección de un acceso inválido.
    sd t0, 56(s0)
    sd t1, 64(s0)
    sd t2, 72(s0)
    li t3, -2                          // Estado −2: el programa entró en trap.
publish:
    fence iorw, iorw                   // Ordenar las escrituras de resultados antes de publicar el estado.
    sd t3, 24(s0)                      // El PS consulta este campo en 0x83FFFF018.
    fence iorw, iorw
halt:
    j halt                             // Esperar en un bucle mientras la PC recupera los resultados.

.section .rodata,"a"                   // Datos de solo lectura incorporados al binario durante el ensamblado.
.balign 64                             // Alinear el inicio de A a un múltiplo de 64 bytes.
matrix_a:                              // Primera mitad de entradas.bin: los 4.096 valores FP32 de A.
    .incbin "entradas.bin", 0, MATRIX_BYTES
.balign 64
matrix_b:                              // Segunda mitad: saltar los 16 KiB de A y tomar los 16 KiB de B.
    .incbin "entradas.bin", MATRIX_BYTES, MATRIX_BYTES
