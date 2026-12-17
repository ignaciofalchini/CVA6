# Prueba de las cuatro vías de la I-cache en KR260

El archivo `icache4.bin` está listo para cargar por JTAG con el bitstream cacheable de 100 MHz y su FSBL. La Boot ROM entrega el control en `0x80000000` desde el CVA6. El A53 escribe esa misma ubicación en `0x800000000`.

## Correr la prueba

Usá una sesión JTAG dedicada. El comando reinicia el PS, carga el bitstream existente, corre su FSBL y escribe la imagen y el buzón en DDR. Cerrá el Hardware Manager de Vivado antes de comenzar.

Abrí XSDB desde una terminal.

```bash
/home/nachofalchi/data/fpga-work/Xilinx/2026.1/Vitis/bin/xsdb
```

En XSDB, ejecutá estas líneas.

```tcl
source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_icache_4vias/jtag.tcl
icache4::probar r1_m1 1
```

El script verifica el PC del A53 y el registro de resultado del FSBL en `0xFFD80060`, comprueba que la DDR está lista y relee el binario completo antes de soltar el CVA6. La rutina usa el cable JTAG configurado en el procedimiento existente (`$::env(KR260_JTAG_SERIAL)`).

La evidencia queda en `prueba_placa_caches/evidencia/icache4_r1_m1/`, con el programa releído, el estado del FSBL, el buzón y `resultado.txt`. Para repetir o correr el control con la I-cache deshabilitada, abrí una sesión nueva y elegí una etiqueta nueva. El comando del control es `icache4::probar r1_m0 0`.

## Saber si pasó

- **`PASS_ICACHE_4VIAS`**. Las firmas coincidieron en la primera pasada y en las 1.024 vueltas calientes. El contador de I-cache registró al menos 256 misses en frío y como máximo 32 en total durante las vueltas calientes. El margen de 32 admite algunos misses del código que mide y dirige la prueba.
- **`FALLO_FUNCIONAL`**. Mirá la dirección, el valor esperado y el leído. Si el CVA6 tomó una excepción, el informe muestra `mepc`, `mcause` y `mtval`. En fase 1, el campo de dirección puede ser el número de un CSR.
- **`INCONCLUSO`**. Las firmas dieron bien y falta evidencia suficiente en los contadores. **`INCOMPLETO`** indica que falta una terminación o que el buzón no corresponde a la sesión.
- **`CONTROL_SIN_ICACHE_OK`**. Resultado esperado en modo 0. El CVA6 deja esos eventos en cero al deshabilitar la I-cache aunque siga leyendo de la DDR.

También podés leer a mano `mrd 0x83FFFF000 26` desde el A53 detenido. En `0x83FFFF018`, el estado de 32 bits es `00000001` si todas las firmas coincidieron, `FFFFFFFF` si falló una comprobación y `FFFFFFFE` si hubo un trap. Para evaluar el criterio de caché mirá también los contadores en `resultado.txt`.

## Qué cubre

El controlador ocupa menos de 2 KiB y usa índices de I-cache fuera de los grupos de prueba. Las cuatro tablas arrancan en `0x80001800`, `0x80002800`, `0x80003800` y `0x80004800`. En cada uno de **64 conjuntos** se ejecuta una línea de 16 bytes de cada tabla. Eso ejercita las cuatro vías y ambas palabras de 64 bits de cada línea. Cada rutina devuelve una firma propia, calculada también a partir de un operando que cambia en cada vuelta. La D-cache queda deshabilitada durante la prueba.

La distribución y las 256 líneas del binario se verificaron localmente. En QEMU, con los CSR de CVA6 sustituidos, se comprobaron las 1.024 vueltas y la detección de una firma incorrecta y de una instrucción ilegal.

La primera corrida física en la KR260, el 27 de noviembre de 2026, dio `PASS_ICACHE_4VIAS`. Coincidieron todas las firmas, con 264 misses en frío y 2 en 1.024 vueltas calientes. La lectura por JTAG de los 19.456 bytes cargados en DDR coincidió con el binario. [Resultado de la corrida](../prueba_placa_caches/evidencia/icache4_20261127_r1_m1/resultado.txt).

El control en la misma placa dio `CONTROL_SIN_ICACHE_OK`. Las 1.024 vueltas tomaron 106.890.025 ciclos con la I-cache apagada y 5.850.152 con la I-cache activa. La aceleración fue de 18,27× para este programa. [Resultado del control](../prueba_placa_caches/evidencia/icache4_20261127_r1_m0/resultado.txt).

Para regenerar el binario, ejecutá `make` en esta carpeta. `icache4.elf` conserva los símbolos para desensamblar o ubicar la causa de un trap.
