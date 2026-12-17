# Prueba dirigida de FPU en KR260

`fpu.bin` ejecuta 25 casos con el bitstream de la campaña a 100 MHz. Configura el estado de punto flotante en modo máquina y deja la I-cache prendida y la D-cache apagada. Escribe en el buzón el resultado binario y las banderas `fflags` de cada caso. El PS lee el buzón por JTAG y compara cada par con `casos.json`. [Especificación RISC-V de precisión simple](https://docs.riscv.org/reference/isa/unpriv/f-st-ext.html) · [Precisión doble](https://docs.riscv.org/reference/isa/unpriv/d-st-ext.html).

- 14 conversiones `FCVT` entre enteros, simple y doble. Hay casos de redondeo al más cercano, hacia cero y hacia arriba, y entradas fuera de rango.
- 11 casos de multiplicación y acumulación. Incluyen `FMADD`, sus variantes con resta o negación, cancelación que exige un solo redondeo, infinito por cero y un producto escalar de cuatro términos con `FMADD.S` encadenadas.

## Cómo repetir

Conectá la placa para una sesión JTAG dedicada y cerrá el Hardware Manager. En XSDB, corré:

```tcl
source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_fpu/jtag.tcl
fputest::probar r1
```

El script reinicia el PS, carga el bitstream y verifica la terminación del FSBL. Luego relee el programa entero desde DDR para comprobar la carga y libera el CVA6. Usá una etiqueta nueva para cada corrida. Los archivos quedan en `prueba_placa_caches/evidencia/fpu_<etiqueta>/`. `PASS_FPU` exige que coincidan los 25 resultados y sus banderas. `resultado.json` conserva todos los valores obtenidos.

`make` recompila el binario. Los 25 casos dieron los resultados esperados en QEMU con los dos CSR de caché propios del CVA6 sustituidos. Una prueba local del analizador también detectó la alteración de un resultado y de una bandera.

## Corrida física del 27 de noviembre de 2026

`PASS_FPU`, con 25 casos correctos de 25. En precisión simple, `1.5 × 2 + 0.25` dio `3.25` y el producto escalar de cuatro términos dio `-6.5`. Los casos de cancelación fusionada devolvieron `-2^-46` en simple y `-2^-104` en doble, ambos exactos. El PS releyó por JTAG los 1.528 bytes del programa cargado y los 512 bytes del buzón. [Resultado por caso](../prueba_placa_caches/evidencia/fpu_20261127_r1/resultado.json) · [Log de XSDB](../prueba_placa_caches/evidencia/fpu_20261127_r1_xsdb.log).
