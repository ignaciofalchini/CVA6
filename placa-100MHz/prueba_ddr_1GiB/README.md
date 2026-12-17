# Barrido de DDR en la KR260

El programa `barrido.bin` arranca desde DDR con el bitstream cacheable de 100 MHz y el FSBL de la campaña. El CVA6 mantiene la I-cache prendida y comprueba que la D-cache está apagada antes y después del barrido.

| Uso | Dirección del CVA6 |
|---|---|
| Programa | `0x80000000–0x80000FFF` |
| Zona de prueba | `0x80001000–0xBFFFDFFF` |
| Configuración de la sesión | `0xBFFFE000–0xBFFFEFFF` |
| Buzón y avance | `0xBFFFF000–0xBFFFFFFF` |

Quedan 1.073.729.536 bytes para probar, repartidos en 1.024 bloques de hasta 1 MiB. El CVA6 recorre la zona completa cuatro veces. Primero escribe una palabra de 64 bits derivada de cada dirección y de un identificador de sesión. En la segunda pasada relee y compara todas las palabras. Repite el par de pasadas con el patrón complementario. Escribir la zona completa antes de la relectura permite detectar si dos direcciones del rango apuntan a la misma memoria.

Al terminar, el PS relee la primera y la última palabra de cada bloque por JTAG. Las 2.048 muestras se contrastan con el patrón final. `PASS_DDR_1GIB` exige cuatro pasadas completas, D-cache apagada y cero errores del CVA6 y del PS.

## Cómo repetir

Cerrá el Hardware Manager, conectá la KR260 y abrí XSDB. Corré el barrido en una sesión JTAG dedicada. El comando reinicia el PS y sobrescribe la zona de prueba de DDR.

```tcl
source /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/prueba_ddr_1GiB/jtag.tcl
ddr1g::probar r1
```

Usá otra etiqueta para cada corrida. El avance aparece en XSDB y los archivos se guardan en `prueba_placa_caches/evidencia/ddr1g_<etiqueta>/`. `resultado.json` contiene el veredicto, los bloques completados y el primer error si lo hubo. `mailbox.bin` contiene el buzón y `muestras_ps.txt` contiene las lecturas del PS.

`make` recompila el binario. La lógica se probó localmente en tres bloques de QEMU con los CSR de CVA6 sustituidos, con un caso correcto y otro con un dato corrupto.

## Corrida física del 27 de noviembre de 2026

El CVA6 completó los 1.024 bloques en cada pasada. Hubo cero diferencias en 268.432.384 comparaciones de palabras de 64 bits y en las 2.048 muestras del PS. El contador registró 13.597.989.067 ciclos para el barrido, unos 136 segundos al reloj nominal de 100 MHz. [Resultado](../prueba_placa_caches/evidencia/ddr1g_20261127_r1/resultado.json) · [Log de XSDB](../prueba_placa_caches/evidencia/ddr1g_20261127_r1_xsdb.log).
