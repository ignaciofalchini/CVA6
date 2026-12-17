# Comparación de D-cache en la KR260

El programa `dcache.bin` usa la Boot ROM, el bitstream cacheable de 100 MHz y el FSBL de la campaña. La I-cache está habilitada en los modos 1 y 3. El modo 1 deja apagada la D-cache y el 3 la enciende. El PS se reinicia al empezar cada corrida.

## Correr desde XSDB

Cerrá el Hardware Manager y usá una sesión JTAG dedicada con la placa conectada. Desde XSDB, corré el modo 1.

```tcl
source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_dcache/jtag.tcl
dcache::probar r1_m1 1
```

En otra sesión, cargá el mismo Tcl y ejecutá `dcache::probar r1_m3 3`. Usá una etiqueta nueva para cada repetición. El script verifica el FSBL y el binario releído desde DDR antes de liberar el CVA6.

## Qué mide y cómo verifica DDR

- Una lectura inicial de 4 KiB y 128 pasadas sobre esos mismos 4 KiB. Se comprueban sus sumas y se leen los contadores de ciclos y misses de la D-cache.
- Un recorrido de 8.192 escrituras de 64 bits sobre 64 KiB. La cuenta de ciclos incluye el `fence` que drena las escrituras.
- Ocho escrituras parciales, una por carril de byte. El CVA6 y el PS comprueban la palabra completa para detectar daños a los bytes vecinos. Estas escrituras ocurren después del tramo medido.

Cada corrida genera patrones con un identificador nuevo. Tras el fin del programa, el PS relee los 64 KiB por JTAG mientras el CVA6 conserva el modo de caché de la corrida. El analizador compara cada palabra con el patrón esperado. `PASS_DDR` significa que pasaron el programa, el checksum de lectura y la comparación completa de la DDR. Los resultados quedan en `prueba_placa_caches/evidencia/dcache_<etiqueta>/`.

`make` recompila el binario. La lógica y el verificador también se probaron en QEMU con los CSR propios de CVA6 sustituidos, incluida la detección de corrupción de un byte vecino.

## Resultado físico del 27 de noviembre de 2026

| Tramo medido | D-cache apagada, ciclos | D-cache prendida, ciclos |
|---|---:|---:|
| Primera lectura de 4 KiB | 16.653 | 10.179 |
| 128 pasadas de lectura sobre 4 KiB | 2.113.794 | 395.731 |
| Escritura de 64 KiB con `fence` | 139.334 | 139.365 |

El PS comprobó los 65.536 bytes en ambas corridas, incluidas las ocho escrituras parciales y los bytes vecinos. Con D-cache prendida hubo 256 misses en la primera lectura y cero en las 128 pasadas siguientes. Las lecturas repetidas fueron 5,34× más rápidas y la escritura difirió en 31 ciclos, un 0,02 % en esta medición. [Modo 1](../prueba_placa_caches/evidencia/dcache_20261127_r1_m1/resultado.json) · [Modo 3](../prueba_placa_caches/evidencia/dcache_20261127_r1_m3/resultado.json).
