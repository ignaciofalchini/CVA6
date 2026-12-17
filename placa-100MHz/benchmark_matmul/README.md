# CVA6 en KR260 · Multiplicación de matrices FP32

**¿Cuánto mejora el cálculo al encender la D-cache?** En la KR260 a 100 MHz, la mediana de cinco repeticiones pasó de **163,52 ms a 24,21 ms**. La aceleración fue **6,75×** para estas matrices de 64 × 64. La I-cache estuvo encendida en ambos modos. Los 49.152 valores de salida coincidieron bit a bit con la referencia.

| Prueba del 27/11/2026 | Primera ejecución | Mediana de las cinco siguientes | MFLOPS |
|---|---:|---:|---:|
| [Modo 1 · sin D-cache](../prueba_placa_caches/evidencia/matmul_20261127_r1_m1/resultado.json) | 16.352.401 ciclos | 16.352.121 ciclos | 3,21 |
| [Modo 3 · con D-cache](../prueba_placa_caches/evidencia/matmul_20261127_r1_m3/resultado.json) | 2.479.134 ciclos | 2.421.399 ciclos | 21,65 |

## 1. Qué escribimos y qué ejecuta el CVA6

1. En la PC, [matrices.py](matrices.py) genera A y B con valores de −9 a 9 y de −8 a 8, respectivamente. Guarda ambas por filas en `entradas.bin`, en formato FP32.
2. Escribimos el programa en ensamblador RISC-V en [matmul.S](matmul.S). Dos directivas `.incbin` incorporan las matrices al código ensamblado.
3. El [Makefile](Makefile) usa GCC y [link.ld](../prueba_placa_caches/src/link.ld) para crear `matmul.elf`. Después, `objcopy` extrae `matmul.bin`. **Este único binario de 33.344 bytes contiene el programa y las entradas.**
4. [jtag.tcl](jtag.tcl) carga la imagen en DDR mediante XSDB. Al liberar el reset, la BootROM del CVA6 salta a `0x80000000`. El programa multiplica seis veces y guarda cada salida por separado.
5. La PC recupera las matrices y el buzón de resultados. [analizar.py](analizar.py) comprueba las respuestas y resume las mediciones.

### Cambios en las matrices

**Receta corta.** En una copia del benchmark, editá `entradas()` en `matrices.py`, guardá y ejecutá `make -B` desde esa copia. Verificá la imagen y cargá el `jtag.tcl` de la copia. Con el mismo tamaño y formato FP32 alcanza con reconstruir el programa. El bitstream y el FSBL siguen sirviendo.

<details>
<summary>Paso a paso · cambiar A[0,0], regenerar los cuatro archivos y ejecutar la variante</summary>

#### 1. Crear una variante junto al original

En **Linux**, ejecutá este bloque una sola vez para esta variante. La carpeta debe quedar al mismo nivel que benchmark_matmul porque el Makefile y Tcl buscan archivos compartidos un nivel más arriba. Solo se copian los cinco archivos fuente necesarios.

```bash
cd /home/nachofalchi/data/fpga-work/mi-trabajo/placa-100MHz
mkdir benchmark_matmul_a00 && cp benchmark_matmul/{Makefile,matrices.py,matmul.S,jtag.tcl,analizar.py} benchmark_matmul_a00/
```

Si la carpeta ya existe, no sobrescribas su contenido. Para retomar el trabajo entrá en ella. Para otro experimento elegí un nombre nuevo y usalo también en XSDB.

#### 2. Editar el archivo Python

Abrí `benchmark_matmul_a00/matrices.py` en tu editor. Dentro de `entradas()`, después de las dos líneas que crean `a` y `b`, agregá **solo** la asignación siguiente justo antes de `return a, b`. Ambas líneas llevan cuatro espacios al comienzo. Dejá un único return.

```python
    a[0][0] = 2
    return a, b
```

Guardá el archivo. Los índices arrancan en cero. El primer valor de A cambia de −8 a 2 y B[0,0] sigue valiendo −8. El primer producto pasa de 64 a −16. Como los demás términos de esa celda siguen iguales, **C[0,0] pasa de 60 a −20**. La modificación puede afectar toda la primera fila de C.

Para cambiar todos los números, reemplazá las fórmulas originales dentro de la misma función. Por ejemplo, `a = [[1 for k in range(N)] for i in range(N)]` y `b = [[2 for j in range(N)] for k in range(N)]` producen una C con 128 en cada celda. En ese ejemplo quitá la asignación puntual y adaptá los valores esperados del paso 4. Si usás números aleatorios, fijá la semilla **dentro** de entradas() para que el generador y el analizador reconstruyan exactamente las mismas entradas.

#### 3. Regenerar todo el software del benchmark

En la terminal de **Linux**, desde la carpeta de la variante:

```bash
cd /home/nachofalchi/data/fpga-work/mi-trabajo/placa-100MHz/benchmark_matmul_a00
make -Bn
make -B
sha256sum -c matmul.bin.sha256
```

`make -Bn` permite ver las órdenes sin ejecutarlas. `make -B` obliga a ejecutar las cuatro reglas, en este orden. Si falla alguna, detenete antes de cargar la placa. El último comando debe mostrar `matmul.bin: OK`.

| Archivo generado | Qué lo genera | Qué contiene |
|---|---|---|
| `entradas.bin` | `python3 -B matrices.py` | A seguida de B, 32.768 bytes FP32. |
| `matmul.elf` | GCC RISC-V, el ensamblador y el enlazador | Código de matmul.S, entradas incorporadas por .incbin y direcciones de link.ld. |
| `matmul.bin` | `objcopy -O binary` | Imagen plana que se copia a DDR. |
| `matmul.bin.sha256` | `sha256sum` | Huella de la imagen recién generada. |

En una edición normal de matrices.py también alcanza con `make`. Usa las fechas de modificación para reconstruir las dependencias. `make -B` resulta práctico para una demostración porque vuelve a ejecutar todo. No hace falta borrar archivos ni ejecutar make clean.

**Qué pasa si solo ejecutás Python.** Se actualiza entradas.bin, pero el ELF y el binario anterior todavía llevan los valores viejos. XSDB carga matmul.bin. Por eso hay que completar la compilación antes de probar. El hash por sí solo tampoco demuestra que elegiste las entradas correctas.

#### 4. Comprobar el cambio sin conectar la placa

Desde `benchmark_matmul_a00`, ejecutá este bloque en Linux. Verifica los datos, el resultado calculado por Python y la presencia de las matrices nuevas al final del binario de esta versión.

```bash
python3 -B - <<'PY'
from pathlib import Path
from struct import unpack_from
from matrices import entradas, fp32, referencia

a, b = entradas()
datos = Path("entradas.bin").read_bytes()
imagen = Path("matmul.bin").read_bytes()
original = Path("../benchmark_matmul/matmul.bin").read_bytes()
c00 = unpack_from("<f", referencia())[0]
print("A[0,0] =", a[0][0], "B[0,0] =", b[0][0], "C[0,0] esperada =", c00)
assert (a[0][0], b[0][0], c00) == (2, -8, -20.0)
assert datos == fp32(a) + fp32(b)
assert imagen.endswith(datos)
assert imagen != original
print("Entradas incorporadas. La imagen difiere de la original.")
PY
```

Si aparece AssertionError, revisá la carpeta, los valores guardados y la compilación. Este control calcula la respuesta esperada en la PC. La confirmación del resultado físico llega después de ejecutar el CVA6.

#### 5. Cargar la variante correcta en XSDB

Seguí las precauciones de la sección 4. La prueba reinicia la placa y escribe la DDR. Abrí XSDB desde la carpeta de placa en una sesión nueva.

```bash
cd /home/nachofalchi/data/fpga-work/mi-trabajo/placa-100MHz
/home/nachofalchi/data/fpga-work/Xilinx/2026.1/Vitis/bin/xsdb
```

En **XSDB**, prestá atención al nombre de carpeta en source. Antes de ejecutar, comprobá que la ruta impresa termina en `benchmark_matmul_a00/matmul.bin`.

```tcl
source benchmark_matmul_a00/jtag.tcl
puts [file join $::matbench::base matmul.bin]
```

```tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
matbench::probar a00_${tag}_m3 3
```

Para repetir con D-cache apagada, cerrá XSDB y volvé a abrirlo. Cargá de nuevo el Tcl de la variante, generá otro tag y ejecutá `matbench::probar a00_${tag}_m1 1`. Para volver al caso original usá `source benchmark_matmul/jtag.tcl` en otra sesión.

#### 6. Qué se actualiza al ejecutar

El script usa el binario, la huella y el analizador de **su propia carpeta**. El analizador importa la función referencia() de la copia de matrices.py. Para este cambio de enteros pequeños, el resultado esperado se recalcula solo. No hay que escribir −20 en el analizador ni generar un archivo de respuestas aparte.

El ensayo crea una carpeta nueva en `prueba_placa_caches/evidencia/matmul_a00_<fecha_hora>_m3/`. Allí quedan la imagen releída, la sesión, el buzón, las seis matrices y el informe. Buscá `PASS_MATMUL` y 24.576 elementos verificados. Guardá la variante con su código intacto para poder reproducir el análisis.

| Si modificás… | Qué hacer |
|---|---|
| Solo las fórmulas de enteros pequeños en matrices.py | `make -B`, control local y nueva corrida. |
| Solo matmul.S o link.ld | `make` reconstruye ELF, binario y huella. Revisá que se conserve la interfaz con el analizador. |
| Solo analizar.py | No requiere compilación. Usá la función analizar sobre evidencia compatible, como en la sección 3. |
| Solo jtag.tcl | Abrí una sesión nueva y cargá el Tcl modificado. |
| N, RUNS, precisión o fracciones con redondeo | Revisá el apartado de variantes al final. Cambian supuestos de memoria o validación. |

</details>

<details>
<summary>Compilación · reproducir el binario sin sobrescribir el original</summary>

```bash
cd /home/nachofalchi/data/fpga-work/mi-trabajo/placa-100MHz/benchmark_matmul
pwd
ls
```

```bash
sha256sum -c matmul.bin.sha256
make -Bn
```

El primer comando comprueba el binario contra su archivo de huella. El segundo muestra las recetas de construcción sin ejecutarlas. `-B` pide considerar todo desactualizado y `-n` solo imprime los comandos de este Makefile.

Este bloque crea un directorio temporal en la PC, conserva la estructura relativa que necesita el enlazador y compara lo generado con el material de la campaña. Se puede repetir sin placa. Ejecutalo desde la carpeta del benchmark.

```bash
tmp=$(mktemp -d)
echo "$tmp"
mkdir -p "$tmp/benchmark_matmul" "$tmp/prueba_placa_caches/src"
cp Makefile matrices.py matmul.S "$tmp/benchmark_matmul/"
cp ../prueba_placa_caches/src/link.ld "$tmp/prueba_placa_caches/src/"
make -C "$tmp/benchmark_matmul"
cmp entradas.bin "$tmp/benchmark_matmul/entradas.bin" && echo "Entradas idénticas"
cmp matmul.bin "$tmp/benchmark_matmul/matmul.bin" && echo "Imagen idéntica"
```

En la recompilación de control, ambos archivos fueron idénticos. El ELF cambió en seis caracteres del nombre temporal de un objeto de GCC. Esos caracteres no forman parte de la imagen plana que recibe el CVA6.

Si estás trabajando deliberadamente sobre una variante, `make` actualiza los productos que considera desactualizados según sus dependencias. `make -B` fuerza su regeneración. **Ambos pueden sobrescribir los productos y su hash en la carpeta donde se ejecutan.** Guardá la versión validada y usá una copia para experimentar. Para esta campaña, el hash del binario de matrices es la siguiente.

```text
6bc3c09f075f64093327639dd645715430c2233b89b64372c3a74d57d344e386
```

```bash
prefijo=/home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-
"${prefijo}nm" -n matmul.elf | grep -E '_start|matmul|matrix_a|matrix_b'
"${prefijo}objdump" -d matmul.elf | less
```

En less, buscá `/fmadd.s` y salí con `q`. El ELF de referencia ubica `_start` en `0x80000000`, `matmul` en `0x80000174`, A en `0x80000240` y B en `0x80004240`. Los primeros 576 bytes contienen código y alineación. Los 32.768 restantes son las entradas. Si cambia el código, revisá de nuevo los símbolos.

</details>

## 2. Cómo se calcula una celda

Para calcular `C[0,0]`, el procesador recorre la primera fila de A y la primera columna de B. El acumulador arranca en cero.

```text
A[0,k]     −8     −3      2      7     −7    …
B[k,0]     −8      0      8     −1      7    …
Acumulado  64     64     80     73     24    … → 60 tras 64 términos
```

La instrucción central de [matmul.S, línea 119](matmul.S#L119) es `fmadd.s ft0, ft1, ft2, ft0, rne`. Multiplica los valores de ft1 y ft2, suma el acumulador ft0 y guarda el resultado en ft0 con un único redondeo. Cada celda necesita 64 FMA. La matriz completa requiere **262.144 FMA**.

**¿Por qué enteros en una prueba de punto flotante?** Usamos la FPU en precisión simple. El valor absoluto de cualquier suma parcial está acotado por 64 × 9 × 8 = 4.608. FP32 representa exactamente esos enteros, así que podemos comparar cada bit sin definir tolerancias. Para estudiar errores de redondeo hace falta otra prueba.

<details>
<summary>Entradas · fórmulas exactas y ejemplo</summary>

```python
A_ik = (3*i + 5*k + (i*k) % 7 + 1) % 19 - 9
B_kj = (7*k + 2*j + (k ^ j) % 11) % 17 - 8
```

En Python, `%` calcula el resto y `^` es XOR bit a bit. El último resto y la resta dejan A entre −9 y 9 y B entre −8 y 8. Para `i = j = k = 0` obtenemos −8 y −8. Los valores varían según la posición y hay productos positivos, negativos y nulos.

</details>

[Guía rápida de instrucciones RISC-V](/home/nachofalchi/data/fpga-work/mi-trabajo/documentos/Guia_RISC-V.md) · Cargas, registros, FPU, saltos y contadores.

<details>
<summary>Mapa de etiquetas · cómo se recorre el programa</summary>

Una etiqueta nombra una dirección. El programa sigue de una línea a la siguiente salvo que una instrucción cambie el recorrido.

1. `_start` instala el manejo de excepciones y lee el modo. `setup` habilita la FPU y prepara las salidas. `poison` llena las seis salidas con un centinela. Al salir del bucle se configuran las cachés y los contadores.
2. `next_run` toma las primeras mediciones y llama a `matmul` con `jal ra, matmul`. Dentro, `row` recorre filas, `col` columnas y `dot` acumula los 64 productos de cada celda.
3. `ret` vuelve a la línea 82, justo después de la llamada. Se guardan los ciclos y los fallos de caché. Si quedan ejecuciones, se vuelve a `next_run`. Al terminar la sexta se salta a `publish`.
4. `bad_setup` indica configuración inválida (−3). `trap` registra una excepción (−2). Ambas rutas llegan a `publish`, que escribe el estado en el buzón. Con éxito escribe 1. El programa queda en `halt`, un bucle infinito.
5. `matrix_a` y `matrix_b` señalan los datos incorporados al binario. Las instrucciones de carga leen esas direcciones.

</details>

<details>
<summary>Ensamblador · recorrido por líneas y registros</summary>

| Líneas | Acción | Motivo |
|---|---|---|
| 1–15 | Define direcciones, N, tamaños y seis repeticiones. | Trabaja con posiciones fijas sin sistema operativo. |
| 16–24 | Desactiva interrupciones, instala el manejador de excepciones en mtvec, apaga D-cache, enciende I-cache y ejecuta fence.i. | Establece el estado inicial y sincroniza la búsqueda de instrucciones. |
| 26–37 | Lee modo y nonce desde CONFIG. Copia la firma, el nonce y el modo al buzón. | Identifica la ejecución y acepta únicamente los modos 1 y 3. |
| 38–52 | Habilita el estado de punto flotante, limpia fcsr y llena las seis salidas con bits a uno. | El centinela permite detectar posiciones que quedaron sin escribir. La preparación queda fuera de la medición. |
| 54–67 | Desplaza el modo un bit a la derecha, configura la D-cache, lee ambos CSR y prepara los contadores. | 1 desplazado da 0 y 3 desplazado da 1. Comprueba que el hardware aceptó la configuración. |
| 69–92 | Llama seis veces a la rutina, calcula diferencias de contadores y avanza a otra salida. | Conserva cada matriz para verificarla después. A y B se reutilizan. |
| 94–102 | Guarda número de ejecuciones, banderas y estado final de la D-cache. | Evita declarar éxito si cambió el modo. |
| 105–132 | Recorre las filas, las columnas y los productos escalares. | Es el cálculo medido. |
| 134–151 | Maneja configuración inválida y excepciones. Publica el estado entre barreras y queda en un bucle. | El PS puede leer resultados estables aunque el CVA6 permanezca encendido. |
| 153–159 | Incorpora ambas matrices al programa. | Evita tener que cargar las entradas por separado. |

En la llamada, `a0` apunta a A, `a1` a B y `a2` a la salida actual. `a3` cuenta filas, `a5` columnas y `t3` términos pendientes. `a4` vale 256, el tamaño en bytes de una fila. `t0` marca el comienzo de la columna de B. `t1` y `t2` recorren los dos operandos.

### Las instrucciones que más importan

```asm
    fmv.w.x ft0, zero
dot:
    flw ft1, 0(t1)
    flw ft2, 0(t2)
    fmadd.s ft0, ft1, ft2, ft0, rne
    addi t1, t1, 4
    add t2, t2, a4
    addi t3, t3, -1
    bnez t3, dot
    fsw ft0, 0(a2)
```

- `fmv.w.x` coloca el patrón de +0,0 en el acumulador. El salto vuelve a dot, después de esta inicialización.
- `flw` trae una palabra FP32 desde cada dirección. `0(t1)` significa desplazamiento cero respecto del puntero t1.
- `fmadd.s` calcula `ft0 = ft1 × ft2 + ft0` con un único redondeo final. `rne` indica redondeo al más cercano con empate al par. Se ejecuta una FMA escalar por término.
- A se almacena por filas. Al avanzar un elemento por la fila, t1 aumenta 4 bytes. Para bajar una fila manteniendo la columna de B, t2 aumenta 64 × 4 = 256 bytes.
- `bnez` vuelve al producto mientras queden términos. `fsw` escribe una sola vez la celda completa. Luego se avanza 4 bytes en C y en el comienzo de la columna de B. Al terminar las columnas se avanza una fila de A.

</details>

## 3. Qué medimos y cómo lo validamos

El CVA6 lee `mcycle` antes de llamar a la rutina y después del `fence` final. El intervalo incluye cálculo, accesos a memoria y finalización de escrituras. La carga por JTAG y la comparación en Python quedan fuera. Separamos la primera ejecución porque las siguientes reutilizan datos de la caché.

Con D-cache activa hubo **2.048 fallos en la primera multiplicación y cero en las cinco siguientes**. A y B ocupan juntas 32 KiB, equivalentes a 2.048 líneas de 16 bytes. Es consistente con la reutilización de ambas matrices. El contador por sí solo no identifica las direcciones.

Python calcula cada producto escalar con enteros exactos y convierte el resultado a FP32. Comprueba los 4.096 elementos de cada salida, los identificadores de sesión, los modos, los contadores y las banderas de la FPU. **El estado 1 del buzón indica que el programa terminó. El analizador emite PASS_MATMUL cuando también verificó las respuestas.**

<details>
<summary>Mediciones · contadores y cálculo de la aceleración</summary>

En las líneas 63–67 se escribe el evento 2 en el CSR 0x324 para contar fallos de D-cache en esta implementación. El CSR 0x320 se pone en cero para permitir el conteo. Se lee el contador 0xB04 y el contador de ciclos mcycle antes y después de la llamada. Las diferencias quedan en el buzón.

```text
preparar punteros → fence → leer misses → leer mcycle
    → llamada, cálculo, retorno y fence de escrituras
→ leer mcycle → leer misses → guardar diferencias
```

El intervalo de ciclos incluye llamada, cargas, FMA, control de bucles, escrituras, retorno y barrera final. La lectura del contador de misses rodea un intervalo ligeramente mayor. Quedan fuera la generación de datos, la carga JTAG, el centinela, la comunicación de resultados y el análisis de Python. El tiempo que tarda XSDB en devolver el control no es el tiempo de la multiplicación.

- **Trabajo por multiplicación.** 64 × 64 salidas con 64 términos cada una dan 262.144 instrucciones FMA. Por convención se cuentan dos operaciones aritméticas por FMA, es decir, 524.288 FLOP. Ejecutar una FMA no implica que tarde un ciclo.
- **Tiempo.** A 100 MHz hay 100.000 ciclos por milisegundo. Las medianas equivalen a 163,52 ms y 24,21 ms.
- **Rendimiento.** Dividí 524.288 por el tiempo en segundos y por un millón. Se obtienen 3,21 y 21,65 MFLOPS.
- **Aceleración.** 16.352.121 / 2.421.399 = 6,75×. La reducción del tiempo es 100 × (1 − 2.421.399 / 16.352.121) = 85,2 %.
- **Corrección.** 4.096 valores por matriz × 6 matrices × 2 modos = 49.152 valores verificados. Ambos modos devolvieron fflags igual a cero.

Con D-cache apagada el contador devolvió cero. Ese cero no significa que todas las lecturas hayan sido hits. El programa evita la D-cache en ese modo. El resultado de 6,75× se refiere al bucle i-j-k, al tamaño y al estado de caché descritos. No mide el efecto de CAST3, ni compara ARM con RISC-V, ni predice cuánto acelerará otra aplicación.

</details>

<details>
<summary>Memoria · direcciones del PS y del CVA6, buzón y lecturas con mrd</summary>

El A53 y el CVA6 ven la misma ventana de DDR de 1 GiB en direcciones diferentes. Conservamos el desplazamiento respecto de la base. Mirá [kr260_addr_pkg.sv](../source/corev_apu/fpga/src/kr260_addr_pkg.sv).

| Región | CVA6 en matmul.S | PS en XSDB | Tamaño utilizado |
|---|---|---|---:|
| Programa con A y B | `0x80000000` | `0x800000000` | 33.344 bytes |
| Seis salidas C | `0x80100000` | `0x800100000` | 98.304 bytes |
| Configuración | `0xBFFFE000` | `0x83FFFE000` | 16 bytes |
| Buzón | `0xBFFFF000` | `0x83FFFF000` | 192 bytes |

Cada C ocupa 16 KiB. La segunda empieza 0x4000 bytes después de la primera. El programa va actualizando el puntero, sin sobrescribir la corrida anterior.

### Cómo interpretar mailbox.bin

El buzón comienza con doce campos de 64 bits en little-endian. Después vienen seis pares de 64 bits. Los desplazamientos de esta tabla están en bytes y se suman a la base del buzón.

| Desplazamiento | Campo | Qué comprobar |
|---|---|---|
| 0x00 | Firma | `0x4D41544D554C3031` identifica el programa. |
| 0x08 | nonce | Identificador generado por el anfitrión. Debe coincidir con sesion.json. |
| 0x10 | modo | 1 o 3. |
| 0x18 | estado, con signo | 0 pendiente, 1 terminó, −2 excepción, −3 configuración inválida. |
| 0x20 y 0x28 | CSR de I-cache y D-cache | 1 y 0 en modo 1. Ambos 1 en modo 3. |
| 0x30 | repeticiones | 6. |
| 0x38, 0x40, 0x48 | mepc, mcause y mtval | Ante una excepción, posición, causa e información adicional. |
| 0x50 y 0x58 | fflags y reservado | Se exige fflags igual a cero para estas entradas. |
| 0x60 en adelante | ciclos y misses | Cada ejecución ocupa 16 bytes. El primer par empieza en 0x60 y el último en 0xB0. |

Ejemplo de lectura desde XSDB después de que termine la prueba y con el A53 seleccionado. Si solo estás estudiando, podés usar los archivos guardados del apartado «Sin placa».

```tcl
mrd 0x83ffff018 1
mrd 0x83ffff060 4
```

La primera lectura consulta los 32 bits bajos del estado. La segunda muestra cuatro palabras de 32 bits, equivalentes a dos números de 64 bits. En la primera corrida con D-cache se guardaron `0025D41E 00000000 00000800 00000000`. Primero viene la parte baja de cada número. Son 2.479.134 ciclos y 2.048 misses. El analizador interpreta los campos completos.

</details>

<details>
<summary>Sin placa · volver a comprobar las doce matrices originales</summary>

En Linux, desde la carpeta del benchmark. El bloque solo lee la evidencia.

```bash
cd /home/nachofalchi/data/fpga-work/mi-trabajo/placa-100MHz/benchmark_matmul
pwd
ls
```

```bash
python3 -B - <<'PY'
from pathlib import Path
import json, struct
from analizar import analizar
from matrices import entradas

a, b = entradas()
print("Fila de A", a[0][:5])
print("Columna de B", [fila[0] for fila in b[:5]])
print("C[0,0]", sum(a[0][k] * b[k][0] for k in range(64)))
base = Path("../prueba_placa_caches/evidencia")
medianas = {}
for modo in (1, 3):
    carpeta = base / f"matmul_20261127_r1_m{modo}"
    informe = analizar(carpeta)
    assert informe == json.loads((carpeta / "resultado.json").read_text())
    assert informe["modo"] == modo
    datos = (carpeta / "resultados_fp32.bin").read_bytes()
    print("Primeros cuatro valores", struct.unpack_from("<4f", datos))
    medianas[modo] = informe["ciclos_mediana_restantes"]
    print(modo, informe["resultado"], informe["elementos_verificados"], medianas[modo])
print("Aceleración", round(medianas[1] / medianas[3], 2))
PY
```

Esperá C[0,0] igual a 60, dos PASS_MATMUL, 24.576 elementos por modo y una aceleración de 6,75. Esta comprobación reproduce el análisis de los datos guardados. Para medir el hardware de nuevo hace falta la placa.

Se recompiló en una carpeta temporal y se reprodujeron los dos informes físicos a partir de los binarios guardados. Como control negativo, se invirtió un bit del último byte de una copia temporal de resultados_fp32.bin. El analizador localizó la discrepancia en la ejecución 6, C[63,63], con 0x43d58000 esperado y 0x42d58000 leído. No se modificó la evidencia original ni se realizó una nueva medición física.

</details>

## 4. Cómo repetir la prueba

**Para aprender los comandos**, seguí la [guía manual de XSDB](../README.md). Explica cómo conectar JTAG, preparar el ARM, leer y escribir memoria, cargar el programa y revisar el buzón.

<details>
<summary>Qué hace el script por dentro, paso a paso</summary>

1. **Elegir el ensayo.** `source benchmark_matmul/jtag.tcl` define procedimientos en la consola. `matbench::probar` recibe una etiqueta y el modo. Comprueba el SHA-256 y exige que la imagen tenga tamaño positivo y múltiplo de cuatro.
2. **Preparar el hardware.** El procedimiento compartido de [board.tcl](../prueba_placa_caches/board.tcl) verifica archivos, reserva una carpeta nueva, conecta JTAG, verifica el cable y selecciona el PSU. Reinicia el sistema, configura la PL y carga el FSBL en Cortex-A53 #0. Lo deja correr 15 segundos y detiene el ARM.
3. **Comprobar el arranque.** Para este FSBL, el PC esperado es 0xFFFC85EC o 0xFFFC85F0 y el estado en 0xFFD80060 debe ser cero. Tras reiniciar el A53, se comprueban nueve registros del sistema. El CVA6 sigue en reset.
4. **Preparar el intercambio.** `mwr 0x83ffff000 0 48` limpia 48 palabras. `mwr 0x83fffe000 3` selecciona ambas cachés para el programa. El script también escribe la parte alta del modo y un nonce de 64 bits para detectar resultados viejos.
5. **Cargar y releer.** `dow -data benchmark_matmul/matmul.bin 0x800000000` copia los bytes. El script recupera 33.344 / 4 = 8.336 palabras en programa_releido.bin, compara todos los bytes y guarda sesion.json.
6. **Ejecutar.** Tras repetir la comprobación de preparación, el script libera el reset del CVA6 mediante GPIO y confirma la liberación. La BootROM salta al programa. El comando con usado anteriormente ejecutaba el FSBL del ARM.
7. **Esperar y extraer.** Consulta el estado cada 250 ms hasta 30 segundos. Descarga el buzón completo y, si el estado vale 1, lee 24.576 palabras FP32 de resultados. Luego llama al analizador de la PC. El último PASS es el que confirma las cuentas.

</details>

### Alternativa automática

**Antes de correr.** Reservá la placa para esta prueba. Los scripts reinician el PS, programan la PL y escriben DDR. Guardá el trabajo en curso. Conectá alimentación y USB-JTAG, seleccioná el arranque JTAG y cerrá Hardware Manager y otras sesiones. La validación espera el cable $::env(KR260_JTAG_SERIAL). Si el cable es distinto, revisá el equipo antes de continuar.

#### Terminal de Linux

Para ejecutar los scripts partimos de **la carpeta de placa, un nivel por encima de este README**. No hace falta recompilar para usar la imagen validada.

```bash
cd /home/nachofalchi/data/fpga-work/mi-trabajo/placa-100MHz
python3 -B prueba_placa_caches/verificar_archivos.py
/home/nachofalchi/data/fpga-work/Xilinx/2026.1/Vitis/bin/xsdb
```

Si el verificador falla, detenete. Es normal que pwd muestre la ruta larga de la campaña porque placa-100MHz es un enlace.

#### Primera sesión de XSDB · Solo I-cache

```tcl
source benchmark_matmul/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
matbench::probar ${tag}_m1 1
```

Esperá a que termine. Guardá el resultado y la ruta de evidencia. Salí con `exit`. Volvé a abrir el ejecutable de XSDB desde la misma terminal de Linux.

#### Segunda sesión de XSDB · Ambas cachés

```tcl
source benchmark_matmul/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
matbench::probar ${tag}_m3 3
```

El sufijo de la etiqueta ayuda a identificar la carpeta. El último argumento numérico decide el modo. Usá una etiqueta nueva en cada ensayo. El script ya conecta y prepara la placa. No mezcles la secuencia manual con la automática. Los mensajes de icache4::probar o cacheprobe::cargar proceden de archivos Tcl compartidos. En esta prueba dejá que matbench::probar siga solo.

<details>
<summary>Archivos de evidencia y solución de errores</summary>

En [evidencia](../prueba_placa_caches/evidencia/) se crea `matmul_<etiqueta>`. En una ejecución exitosa deben aparecer los siguientes archivos.

| Archivo | Qué permite comprobar |
|---|---|
| `programa_releido.bin` | Qué bytes se leyeron de la DDR después de cargar el programa. |
| `sesion.json` | Qué identificador, modo y huella se usaron. |
| `mailbox.bin` | Qué informó el CVA6 y qué valores tuvieron los contadores. |
| `resultados_fp32.bin` | Las seis matrices que calculó el procesador. |
| `resultado.json` | El informe del analizador, con la primera medición y la mediana de las siguientes. |

Guardá también la consola de XSDB si querés documentar el arranque. Un error temprano puede dejar una carpeta incompleta. No la reutilices ni la cuentes como una corrida válida.

| Síntoma | Qué revisar |
|---|---|
| source no encuentra el archivo | Desde placa-100MHz usá `source benchmark_matmul/jtag.tcl`. Desde la carpeta de este README usá `source jtag.tcl`. Confirmá con pwd. |
| make no encuentra link.ld | Copiá también la ruta hermana prueba_placa_caches/src/link.ld como en el apartado «Compilación». |
| Falló el hash | Compará la imagen con la versión que querías ejecutar. Regenerar la huella sin revisar el cambio elimina el valor de la comprobación. |
| No coincide el PC del FSBL o falla la relectura | Conservá la consola y no liberes manualmente el reset. Revisá la pareja bitstream y FSBL, la alimentación y el cable. |
| Estado pendiente o excepción | Revisá el buzón, el tiempo de espera y, ante un trap, mepc, mcause y mtval. Un estado −3 apunta a configuración o contadores. |
| El analizador encuentra una celda distinta | Identificá corrida, fila y columna. Compará el producto escalar de esa fila y columna con los bits recuperados. |
| Ya existe resultado.json | Para releer usá el bloque del apartado «Sin placa». La herramienta de consola reserva ese nombre para una salida nueva. |

</details>

<details>
<summary>Qué cambiar para probar fracciones, FP64 u otros tamaños</summary>

- **Fracciones.** Mantener este caso como control. Para medir error, redondear primero las entradas a FP32 y calcular además una referencia de mayor precisión. La igualdad exacta actual, la generación de A y B y la exigencia de fflags cero requieren revisión. Una FMA redondea una sola vez. Una multiplicación y una suma separadas pueden producir otros bits.
- **FP64.** Cambiar el empaquetado a 8 bytes por dato, los desplazamientos, el ancho de fila, las cargas y escrituras, las operaciones fusionadas, la extensión D de compilación y el analizador. Ajustar la cantidad de palabras leídas por Tcl. Comparar el efecto en memoria además del tiempo.
- **Otro tamaño o cantidad de corridas.** Mantener N y RUNS sincronizados en Python y ensamblador. Recalcular espacio, límites del enlace, centinelas, buzón, conteo de salidas en jtag.tcl y tiempo de espera. No alcanza con editar una sola constante.
- **Estudiar localidad.** Probar B transpuesta o cambiar el orden de los bucles. Declarar si el costo de transponer forma parte de la medición. Mantener el resto fijo y validar nuevamente todas las salidas.

Estas variantes son propuestas. Los resultados de esta guía corresponden únicamente al caso FP32 original de 64 × 64.

</details>
