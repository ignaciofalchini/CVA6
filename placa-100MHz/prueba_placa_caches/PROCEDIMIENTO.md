# Prueba dirigida de cachés CVA6 en KR260

Las pruebas dirigidas de I-cache y D-cache pasaron en la KR260 el 27 de noviembre de 2026. La matriz general de I/D-cache con capturas ILA sigue pendiente. La variante tiene cierre STA a 100 MHz, con margen que redondea a cero. [Prueba con I-cache](evidencia/icache4_20261127_r1_m1/resultado.txt) · [Control sin I-cache](evidencia/icache4_20261127_r1_m0/resultado.txt) · [Comparación de D-cache](../prueba_dcache/README.md).

## Objetivo y respaldo

Comprobar arranque desde DDR, corrección de datos con I/D-cache, reutilización mediante contadores y tráfico AXI, reemplazo de datos y sincronización de instrucciones con `fence.i`. No valida toda la ISA, FPU, toda la DDR ni coherencia concurrente con ARM.

Se conserva íntegro el paquete conocido bueno sin cachés:

`/home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/implementacion_ddr/paquete_ddr_100mhz/`

La variante bajo prueba es:

`/home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/paquete_ddr_100mhz/`

Usar BIT, LTX y FSBL de la misma carpeta. No modificar esos paquetes ni el proyecto original de Vivado. El script usa solo rutas de la variante y verifica los hashes de ambos paquetes y los 4.032 archivos protegidos antes de conectar.

La prueba reinicia el PS y escribe DDR: realizarla en una sesión JTAG dedicada, sin Linux ni otro software usando la memoria. Nunca cargar ni reinicializar desde ARM mientras corre CVA6. El A53 se reinicia y queda detenido antes de cargar; no se ejecuta la aplicación ARM antigua. HP0 no ofrece coherencia automática.

## Qué incluye la prueba

La configuración congelada declara cacheable `0x80000000..0xBFFFFFFF`. Tiene I-cache de 16 KiB y D-cache de 32 KiB, ambas con líneas de 16 bytes; D-cache es **write-through**. Los CSR específicos de CVA6 son `0x7C0` (I) y `0x7C1` (D). Este programa y sus secuencias se prepararon para esa configuración; no trasladarlas sin revisión a una caché write-back.

`cache_probe.bin` arranca en `0x80000000`, sin stack, libc, MMU, interrupciones ni FPU. Primero deshabilita las cachés; carga el modo solicitado y un identificador nuevo; inicializa los datos sin D-cache y selecciona el modo. Las FSM del RTL vacían/inicializan las cachés al habilitarlas. También hay esperas de propagación y barreras. Lee los CSR y guarda sus valores.

| Modo | I-cache | D-cache | Propósito |
|---|---|---|---|
| 0 | Deshabilitada | Deshabilitada | Control con el mismo bitstream y programa |
| 1 | Habilitada | Deshabilitada | Aislar caché de instrucciones |
| 2 | Deshabilitada | Habilitada | Aislar caché de datos |
| 3 | Habilitada | Habilitada | Integración de ambas |

Cada corrida realiza:

1. Dos ejecuciones idénticas de un kernel de 512 instrucciones `addi` (2 KiB). La primera sigue a `fence.i`; la segunda reutiliza el kernel. Checksum esperado: 512 en ambas.
2. Dos lecturas de los mismos 4 KiB, con checksum calculado independientemente. Caben en D-cache. Se miden ciclos, instrucciones retiradas y misses I/D en las dos pasadas.
3. Lectura/verificación, modificación y relectura de 64 KiB, más que los 32 KiB de D-cache, con comparación individual de 8.192 palabras.
4. Escritura y lectura de un byte, comprobando extensión con signo y sin signo, y restauración del patrón.
5. Ejecutar una función que devuelve 1; cambiar su instrucción desde CVA6, hacer `fence` y `fence.i`, y verificar que devuelve 2. No exigir que se vea un valor viejo antes de `fence.i`.
6. Deshabilitar D-cache y releer los 64 KiB, comprobando propagación a DDR. Solo entonces publicar el PASS, con D-cache deshabilitada y barreras. El host relee también los 64 KiB.

El evento HPM 1 corresponde a misses I y el 2 a misses D en `source/core/perf_counters.sv`. Cuando la caché está deshabilitada, esos eventos pueden ser cero aunque haya tráfico DDR: **cero misses no significa hits**. El analizador exige, para cada caché habilitada, al menos 16 misses en frío y una reducción de más de 4 veces en caliente. Es un criterio dirigido de evidencia; si no se cumple, registrar INCONCLUSO e investigar contadores/ILA, sin atribuir automáticamente el problema a la caché. No comparar los contadores en crudo con el modo deshabilitado para calcular hit rate.

Los tiempos incluyen instrumentación y no son resultados de benchmark. La mejora de ciclos por sí sola tampoco valida una caché.

## Preparación local (sin conectar la placa)

En una terminal:

```bash
cd /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_placa_caches
python3 verificar_archivos.py
```

El programa ya está compilado. `build/build.json` identifica el compilador y checksum de referencia; `build/cache_probe.dis` y `build/symbols.txt` permiten revisar instrucciones y direcciones. No hace falta volver a sintetizar ni compilar para cambiar entre los cuatro modos. Si se cambia el programa, reconstruir y revisar el manifiesto antes de usarlo; no editar las imágenes dentro de los paquetes congelados.

Conectar JTAG y alimentación como en la guía conocida buena. El cable esperado es `$::env(KR260_JTAG_SERIAL)`; con otro cable, detener y revisar la identidad de la placa antes de cambiar ese dato. Vivado debe estar desconectado durante reset/FSBL.

## Una corrida, paso a paso

Esta secuencia usa `cache_probe.bin` para la prueba general de I/D-cache. Después, hacé la [prueba de las cuatro vías de la I-cache](#prueba-de-las-cuatro-vías-de-la-i-cache) en una sesión nueva.

### 1. Registrar la terminal y preparar la variante

Desde la carpeta anterior, abrir `xsdb` registrando toda la consola (usar un nombre nuevo):

```bash
script -q -f evidencia/terminal_r1_m0.log -c /home/nachofalchi/data/fpga-work/Xilinx/2026.1/Vitis/bin/xsdb
```

Dentro de `xsdb`:

```tcl
source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_placa_caches/board.tcl
cacheprobe::preparar 0 r1_m0
rrd pc
```

`preparar` hace reset completo, programa la FPGA **primero**, corre el FSBL **una sola vez** durante 15 segundos y detiene el A53. No libera CVA6.

**Comprobación manual obligatoria:** guardar la salida real de `rrd pc`. Para el FSBL nuevo, `XFsbl_Loop` está en `0xFFFC85EC` (`wfe`) y `0xFFFC85F0` (salto). Solo se aceptan esos valores. Se verificaron contra el ELF del paquete nuevo. Si está en `psu_init.c` u otra dirección, no continuar ni repetir `con` a ciegas: guardar el fallo y volver a empezar desde reset completo, con Vivado desconectado. Los registros de DDR/reloj por sí solos no prueban que terminó el FSBL.

Pasar el PC realmente leído, por ejemplo, **solo si fue ese valor**:

```tcl
cacheprobe::cargar 0xFFFC85F0
```

Esta confirmación es manual; el script no afirma haber leído el PC automáticamente. Luego reinicia solo el A53, comprueba reloj IOPLL/10, entrenamiento DDR `80004FFF`, DDR normal, HP0 de 64 bits y reset CVA6 retenido. Borra el buzón, genera un nonce, carga el programa como datos y compara su relectura completa. Una diferencia detiene el flujo sin liberar el reset. Guarda `session.json` y el binario releído.

### 2. Armar el ILA

Abrir una consola **nueva de Vivado, sin proyecto XPR**. Usar el Hardware Manager únicamente; no sintetizar ni aceptar actualización de IP. No pulsar Program Device ni escribir salidas del VIO. El script carga el LTX de la variante; la FPGA ya fue programada por xsdb.

En la consola Tcl de Vivado:

```tcl
source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_placa_caches/ila.tcl
cacheila::armar /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_placa_caches/evidencia/r1_m0 i_caliente
```

Revisar los comparadores impresos. Solo deben tener condiciones activas `m_debug_commit_valid == 1` y `m_debug_commit_pc == PC del símbolo seleccionado`. Todas las demás sondas deben estar en indiferente (`X`). Si hay condiciones antiguas de dirección AXI, quitarlas desde Trigger Setup. Después:

```tcl
cacheila::iniciar
```

Debe quedar esperando trigger. No se modifica `CONTROL.TRIGGER_MODE`, que es de solo lectura. El estado se consulta con `STATUS.CORE_STATUS`.

### 3. Ejecutar y guardar

Volver a `xsdb`:

```tcl
cacheprobe::ejecutar
```

Libera el reset una vez, espera hasta 30 segundos, guarda el buzón y, si el programa informa PASS, relee los 64 KiB desde el PS. Ejecuta el analizador. En Vivado:

```tcl
cacheila::guardar
```

Guarda `ila.csv` únicamente si la captura está FULL. Conservar también log/journal de Vivado. Si no se disparó, no inventar una captura ni sobrescribir la evidencia anterior.

Al terminar, desconectar Vivado y `xsdb` antes de la siguiente preparación. No usar VIO ni reset parcial para repetir: cada corrida empieza con reset completo y programa recién cargado. `mutable_code` se modifica durante el test, por lo que reutilizar la DDR sin recargar no reproduce la condición inicial.

## Matriz mínima y repeticiones

Ejecutar las cuatro filas, con etiqueta nueva y preparación completa en cada una. Cambiar el número de modo en `preparar`, el nombre del log y la carpeta en `armar`.

| Etiqueta | Modo | Trigger recomendado |
|---|---:|---|
| `r1_m0` | 0 | `i_caliente` |
| `r1_m1` | 1 | `i_caliente` |
| `r1_m2` | 2 | `d_caliente` |
| `r1_m3` | 3 | `d_caliente` |

Repetir como `r2_m0..r2_m3` y `r3_m0..r3_m3` para un mínimo de tres corridas por modo. Para comprobar además el final con ILA, hacer una corrida nueva de modo 3 con trigger `fin`; para el salto ROM->DDR, usar `arranque` en otra corrida. Los 2048 samples cubren unos 20,48 microsegundos y no todo el programa. No atribuir ausencia de tráfico fuera de esa ventana a un fallo o a un hit.

## Criterios de aceptación y evidencia

El PASS del buzón significa que las comprobaciones funcionales del programa terminaron. **No alcanza por sí solo para declarar validadas las cachés.**

- `session.json`: modo y nonce coinciden con el buzón; se conserva la salida real de PC del FSBL y los registros previos.
- `analisis.json`: `CONTROL_SIN_CACHE_FUNCIONAL` para modo 0; `FUNCIONAL_Y_CONTADORES_COMPATIBLES` para modos 1, 2 y 3. La relectura física de todos los datos debe coincidir con el patrón invertido.
- Ambas pasadas I devuelven 512; ambas pasadas D el checksum `6101064315088927744`.
- Para la caché habilitada, los misses bajan al repetir el trabajo. Si los CSR dicen habilitada pero los misses en frío son cero, el resultado es INCONCLUSO: podría seguir siendo memoria no cacheable o fallar la instrumentación.
- En ILA, corroborar instrucciones retiradas dentro del kernel y, en la fase caliente con I habilitada, menor necesidad de fetch AXI que con I deshabilitada. Para D, corroborar que el bucle caliente sí ejecuta cargas de la zona `0x80100000..0x80100FFF`, con menor tráfico de lectura de esa zona que en modo D deshabilitado. Filtrar por direcciones: el AXI comparte instrucciones y datos. Usar `ARVALID && ARREADY`, y para respuestas `RVALID && RREADY`; no contar direcciones simplemente estables como transacciones. Las respuestas observadas deben ser OKAY.
- Las líneas son de 16 bytes: el tamaño/longitud de los fills puede aportar evidencia adicional, pero no reemplaza las comprobaciones anteriores. Las escrituras WT siguen llegando a DDR aun con D-cache activa; su presencia no implica que esté apagada.
- Los cuatro modos deben dar resultados funcionales iguales, y las tres repeticiones deben ser consistentes. Registrar cada fallo o timeout; no borrar los intentos fallidos ni contar reintentos ocultos como repetibilidad.

El analizador de `cache_probe.bin` deja `validacion_ila=PENDIENTE_REVISION_MANUAL` incluso ante datos compatibles. Revisar las capturas y recién entonces escribir un acta con hashes, modos, resultados y límites. La ejecución física de esta matriz sigue pendiente.

## Si falla

Guardar consola, `session.json`, `mailbox.bin`, `analisis.json`, captura si existe y fase. En el buzón, el estado está a +24 bytes: 0 en curso, 1 funcional completo, -1 comparación fallida, -2 excepción. La fase está a +32; +40/+48/+56 contienen dirección/esperado/leído, o `mepc`/`mcause`/`mtval` para TRAP. Para checksum, la dirección puede ser el final del bucle y no una palabra concreta. Un timeout requiere examinar PC/AXI; no significa automáticamente un fallo de caché.

No detener/resetear el CVA6 con VIO mientras hay tráfico AXI. Desconectar Hardware Manager y volver a la secuencia de reset completo del PS. Si el flujo se atasca durante entrenamiento DDR, conservar PGSR0 y PC; las incidencias anteriores mostraron entrenamiento fallido sin error visible en la consola del FSBL.

## Prueba de las cuatro vías de la I-cache

- [x] Primera corrida física con la I-cache habilitada el 27 de noviembre de 2026. Dio `PASS_ICACHE_4VIAS`, con todas las firmas correctas, 264 misses en frío y 2 misses en 1.024 vueltas calientes. [Resultado](evidencia/icache4_20261127_r1_m1/resultado.txt) · [Log de XSDB](evidencia/icache4_20261127_r1_m1_xsdb.log).
- [x] Control físico con la I-cache apagada el 27 de noviembre de 2026. Dio `CONTROL_SIN_ICACHE_OK` y todas las firmas coincidieron. [Resultado](evidencia/icache4_20261127_r1_m0/resultado.txt) · [Log de XSDB](evidencia/icache4_20261127_r1_m0_xsdb.log).

Las mismas 1.024 vueltas tomaron **5.850.152 ciclos con la I-cache habilitada** y **106.890.025 ciclos con la I-cache apagada**. Con el mismo bitstream y binario y la D-cache apagada en ambas corridas, habilitar la I-cache dio una aceleración de **18,27× en esta prueba**. El contador de misses queda en cero en el control porque el RTL solo registra el evento cuando la I-cache está activa y la dirección es cacheable.

Usá el mismo bitstream cacheable de 100 MHz y su FSBL. El programa ejecuta una línea de cada vía en 64 conjuntos, incluida la vía de la BRAM `RAMB36_X2Y13` señalada por Vivado. Comprueba una firma por llamada durante una pasada en frío y 1.024 vueltas en caliente. La D-cache queda apagada. [Binario `icache4.bin`](../prueba_icache_4vias/icache4.bin) · [Cómo se construyó el programa](../prueba_icache_4vias/README.md).

1. Cerrá el Hardware Manager y abrí una sesión nueva de XSDB con la placa conectada. Desde la terminal, ejecutá `/home/nachofalchi/data/fpga-work/Xilinx/2026.1/Vitis/bin/xsdb`.
2. Corré la prueba con I-cache habilitada. El comando reinicia la placa, ejecuta el FSBL, comprueba su PC y su registro de estado, carga el binario y lo relee desde DDR antes de soltar el CVA6.

   ```tcl
   source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_icache_4vias/jtag.tcl
   icache4::probar r1_m1 1
   ```

3. Consultá `evidencia/icache4_r1_m1/resultado.txt` en esta carpeta. El script muestra el mismo resultado en XSDB.

   | Resultado | Qué registrar |
   |---|---|
   | `PASS_ICACHE_4VIAS` | Todas las firmas correctas, al menos 256 misses en frío y hasta 32 misses en total en caliente. |
   | `FALLO_FUNCIONAL` | Dirección y valores esperado y leído, o datos de la excepción. |
   | `INCONCLUSO` | Las firmas coincidieron. Guardar los contadores para revisar por qué quedaron fuera del criterio. |
   | `INCOMPLETO` | Guardar el buzón y la consola para revisar la terminación o la identidad de la corrida. |

4. Para el control, abrí otra sesión de XSDB, cargá el mismo `jtag.tcl` y ejecutá `icache4::probar r1_m0 0`. El resultado esperado es `CONTROL_SIN_ICACHE_OK`. Usá una etiqueta nueva para cada repetición.

## Comparación de D-cache prendida y apagada

- [x] Comparar en la KR260 con el mismo bitstream y binario, y con la I-cache activa en ambas corridas. El modo 1 apaga la D-cache y el modo 3 la prende. El 27 de noviembre de 2026, ambos dieron `PASS_DDR`. En cada corrida, el PS releyó 64 KiB de DDR y verificó las palabras completas, incluidos los bytes vecinos de las ocho escrituras parciales. [Control](evidencia/dcache_20261127_r1_m1/resultado.json) · [D-cache prendida](evidencia/dcache_20261127_r1_m3/resultado.json).

Las 128 pasadas de lectura sobre 4 KiB pasaron de 2.113.794 a 395.731 ciclos al prender la D-cache, una aceleración de 5,34×. La escritura de 64 KiB, con el `fence` incluido, pasó de 139.334 a 139.365 ciclos. [Procedimiento para repetir y tabla completa](../prueba_dcache/README.md).

## Barrido de la ventana DDR de 1 GiB

- [x] El 27 de noviembre de 2026, el barrido dio `PASS_DDR_1GIB` en la KR260 con el mismo bitstream de 100 MHz y la D-cache apagada. Se probaron 1.073.729.536 bytes entre `0x80001000` y `0xBFFFDFFF`. Los 12 KiB restantes alojan el programa, la configuración y el buzón. El CVA6 verificó dos patrones complementarios en los 1.024 bloques y el PS releyó 2.048 palabras por JTAG. Ambas verificaciones dieron cero diferencias. [Resultado](evidencia/ddr1g_20261127_r1/resultado.json) · [Cómo repetir](../prueba_ddr_1GiB/README.md).

## Prueba de la FPU

- [x] La prueba dirigida de la FPU dio `PASS_FPU` el 27 de noviembre de 2026 en la KR260 con el mismo bitstream de 100 MHz. Pasaron las 14 conversiones y los 11 casos de multiplicación y acumulación en precisión simple y doble. Coincidieron los bits del resultado y las banderas de los 25 casos. [Resultado por caso](evidencia/fpu_20261127_r1/resultado.json) · [Cómo repetir](../prueba_fpu/README.md).

## Benchmark de multiplicación de matrices

- [x] El 27 de noviembre de 2026, el benchmark de 64 × 64 en FP32 dio `PASS_MATMUL` con la D-cache apagada y prendida. El PS releyó las seis matrices de cada modo desde DDR y los 49.152 elementos coincidieron bit a bit con la referencia. Con el mismo bitstream de 100 MHz y la I-cache prendida en ambos modos, la mediana de las cinco repeticiones pasó de 16.352.121 a 2.421.399 ciclos por multiplicación, una aceleración de 6,75×. [Control](evidencia/matmul_20261127_r1_m1/resultado.json) · [D-cache prendida](evidencia/matmul_20261127_r1_m3/resultado.json) · [Cómo repetir](../benchmark_matmul/README.md).

## Volver al respaldo conocido bueno

1. Guardar toda la evidencia y desconectar Hardware Manager.
2. Ejecutar `python3 verificar_archivos.py`; debe confirmar los paquetes y archivos protegidos intactos.
3. Usar el procedimiento manual original, sin editarlo:

`/home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/implementacion_ddr/paquete_ddr_100mhz/LEEME.md`

4. Desde reset completo, cargar **los tres archivos del respaldo**: `kr260_top.bit`, `kr260_fsbl_100mhz_patched.elf` y `memory_test_ddr.bin`; en Vivado seleccionar también su `kr260_top.ltx`. No usar `board.tcl` de esta suite para volver al respaldo, porque está fijado a la variante nueva y a otro protocolo de buzón.
5. Comprobar el PASS original: `mrd 0x83FFFF000 2` debe dar `00000001 00000000`, además de los patrones de memoria definidos por esa guía. Guardar esa corrida como regresión del respaldo.

## Fuentes y verificación local

La suite consulta la configuración y RTL congelados de la campaña: `source/core/include/cv64a6_imafdc_sv39_config_pkg.sv`, `source/corev_apu/fpga/src/ariane_kr260.sv`, `source/core/csr_regfile.sv`, `source/core/cache_subsystem/cva6_icache.sv`, `source/core/cache_subsystem/wt_dcache_missunit.sv`, `source/core/perf_counters.sv`, `source/core/commit_stage.sv` y `source/core/cva6.sv`. En estos últimos, la retirada de fences espera que no haya stores pendientes y el write buffer esté vacío. No se usa un flush D-cache genérico de otra implementación.

Las pruebas locales de `test_analizar.py` usan evidencia sintética para comprobar que se rechazan nonces antiguos, datos corruptos, TRAP, timeout y ausencia de evidencia de caché. La simulación lógica opcional de `cache_probe.bin` sustituye los CSR propios de CVA6 y comprueba el programa y sus patrones. Las capturas ILA de esa matriz siguen pendientes.
