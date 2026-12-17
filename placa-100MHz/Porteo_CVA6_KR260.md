# Porteo de CVA6 a la KR260
Guía para repetir el porteo sobre la versión de Fran · 17 de diciembre de 2026

**Objetivo.** Ejecutar en la lógica programable de la KR260 el CVA6 de Fran, con acceso a la DDR del PS, carga de programas por XSDB, cachés operativas y reloj de 100 MHz. Mantener su decoder y sus instrucciones de reducción. Este documento reconstruye el trabajo anterior y define cómo verificar la migración. La nueva versión todavía no se sintetizó ni se probó.

## 1. De dónde tomar cada cosa

| Referencia | Qué contiene |
|---|---|
| [FaMAF 8ce73cb49](https://github.com/FaMAF-CVA6-Project/CVA6/commit/8ce73cb4944a5a793a3a2b6e07f2c810356d4b74) | Punto de partida de Ignacio. Usarlo como extremo inicial del diff. |
| [Ignacio cc43e91e9](https://github.com/ignaciofalchini/CVA6/tree/cc43e91e98d4bc6519d2064ac2dc1ede2a9cf78a) | Estado del 6/11. ROM mínima, ejecución desde DDR y prueba a 100 MHz con la región de prueba sin caché. |
| [Campaña de placa](./README.md) | Variante cacheable. Fuentes en `source/`, artefactos en `paquete_ddr_100mhz/` y resultados del 27/11 en `prueba_placa_caches/evidencia/`. |
| Versión de Fran | Registrar el SHA del repositorio completo y de CVFPU, los submódulos y la configuración que simuló. El paquete suelto de reducción no permite reconstruir por sí solo esa base. |

**El commit de noviembre por sí solo no reproduce la variante cacheable.** Comparé las dos versiones de los cuatro archivos modificados de core, el top, el paquete de direcciones y el wrapper de la placa. Entre esos archivos, la diferencia está en [ariane_kr260.sv de la campaña](./source/corev_apu/fpga/src/ariane_kr260.sv), líneas 85–89. Ver el [cambio exacto de cachés](./cache_change.diff). El directorio de trabajo de Ignacio también contiene ediciones locales posteriores en ariane_pkg y el proyecto Vivado. Usar los commits fijos para separar esas ediciones.

## 2. Arquitectura que hay que conservar

```text
PC con XSDB ── JTAG de Xilinx ── PS · Cortex-A53 #0 · FSBL
                                  │ inicializa DDR, reloj y reset
PL · CVA6 ── AXI xbar ── atomics ── traducción de direcciones ── HP0 del PS ── DDR
                ├── ROM de arranque
                ├── CLINT
                └── módulo de debug
```

El ARM prepara la plataforma. El CVA6 arranca desde ROM al liberar su reset y busca el programa en DDR. El JTAG propio del CVA6 queda en reset. ILA y VIO usan la cadena JTAG de Xilinx. Para cambiar el programa alcanza con recargar la DDR mientras el CVA6 está detenido. Una modificación del RTL requiere regenerar el hardware.

Las rutas de código de las secciones siguientes parten de la raíz del repositorio. Para abreviar, `FPGA` representa `corev_apu/fpga`. El apéndice enumera los archivos con sus rutas completas dentro del árbol.

## 3. Cambios del porteo, por componente

### Selección de placa y compilación

- **Makefile raíz.** Se agregó `BOARD=kr260`, parte `xck26-sfvc784-2LV-c` y placa `xilinx.com:kr260_som:part0:2.0`. Al generar las fuentes Tcl se excluyeron el wrapper Xilinx genérico, sus periféricos, el ventilador y Ethernet heredados. Se conservaron núcleo, cachés, AXI, debug, CLINT y ROM. En la nueva base partir de la lista de Fran y comprobar dependencias y orden de paquetes.
- **FPGA/Makefile y scripts.** Se agregaron objetivos de síntesis mínima, de debug y de sistema, preparación del proyecto, inspección del PS, lint y controles previos a síntesis. Los objetivos iniciales solo sintetizan. El flujo completo requiere implementación, ruteo y bitstream. Se redujo el paralelismo de generación de IP por memoria disponible en la PC. Es una adaptación del entorno.
- **Reloj.** El valor histórico de 40 ns del Makefile corresponde al prototipo. El diseño final usa `pl_clk0` del PS a **100 MHz, período 10 ns**. En `FPGA/constraints/kr260.xdc` se delegó la restricción al XDC del PS. Revisar `report_clocks` y la configuración real programada por el FSBL. Evitar declarar dos veces el reloj.
- **Herramientas.** La referencia se armó con Vivado/Vitis 2026.1 y configuración `cv64a6_imafdc_sv39`. El proyecto guardado es `FPGA/ariane_kr260_debug/ariane_kr260_debug.xpr`. Su nombre conserva la historia del prototipo. El top final es `kr260_top`.

### Sistema alrededor del núcleo

| Archivo bajo FPGA/src | Función y criterio de migración |
|---|---|
| `ariane_kr260.sv` | Integra el núcleo con el crossbar, ROM, CLINT, debug y adaptador de operaciones atómicas. Exporta la memoria por AXI. Adaptar tipos, parámetros y puertos al CVA6 de Fran. Revisar la función de configuración local, incluida la anulación de RVZiCond y las reglas de memoria. |
| `kr260_addr_pkg.sv` | Define las dos ventanas de DDR y la función de traducción. Mantener los cálculos en 64 bits antes de pasar la dirección al PS. |
| `kr260_top.sv` | Une el sistema con el wrapper del Block Design, reloj, reset, ILA y VIO. Traduce las direcciones tanto en lecturas como en escrituras y adapta IDs. |
| `ariane_kr260_system.sv` | Etapa de integración anterior. Consultar para reconstruir el desarrollo. Evitar seleccionarla como top del diseño final. |
| `ariane_xilinx.sv` | El cambio registrado es un comentario y espacio en blanco. No hace falta trasladarlo. |

**Block Design.** Se comenzó con BRAM de 8 KiB para aislar problemas de AXI y reset. El diseño final usa `kr260_ps_ddr_bd` con Zynq UltraScale+ MPSoC y puerto `S_AXI_HP0_FPD`. En Vivado elegir ese BD, regenerar sus productos y el wrapper administrado por Vivado. El BD antiguo `ariane_kr260_ps_bd` corresponde a la fase BRAM. Verificar los parámetros del BD guardado frente a los Tcl históricos antes de regenerar. Descartar referencias incrementales a checkpoints ajenos a la nueva compilación.

**AXI.** Bus de datos de 64 bits. El top extiende los IDs de solicitud de 5 a 6 bits con cero y recupera los 5 bits bajos de BID y RID. Conservar ráfagas, strobes, respuestas y señales valid/ready. Si Fran cambió el número de maestros, recalcular los anchos. Verificar que no se pierdan bits significativos y que las respuestas lleguen al solicitante correcto. El adaptador de atómicos está antes del enlace al PS.

### DDR, cachés y buzón

| Uso | Vista CVA6 | Vista PS / XSDB |
|---|---|---|
| Inicio de DDR y entrada del programa | `0x80000000` | `0x800000000` |
| Configuración de la campaña | `0xBFFFE000` | `0x83FFFE000` |
| Buzón de resultados | `0xBFFFF000` | `0x83FFFF000` |
| Estado del benchmark de matrices | `0xBFFFF018` | `0x83FFFF018` |
| Último byte de la ventana | `0xBFFFFFFF` | `0x83FFFFFFF` |

La ventana mide 1 GiB. La dirección física es `0x800000000 + (dirección_CVA6 - 0x80000000)`. Reservar el rango completo en el PS. Revisar los límites del decodificador de direcciones, el BD y el linker. La traducción aritmética por sí sola no impide accesos fuera del rango.

Durante la puesta en marcha se forzó la región sin caché con el define histórico `KR260_MEMORY_TEST_BOOTROM`. Así una lectura de control debía alcanzar la memoria. En la campaña final se reemplazó ese condicional en la configuración de `ariane_kr260.sv` por estas reglas:

```systemverilog
cfg.NrCachedRegionRules = unsigned'(1);
cfg.CachedRegionAddrBase = 1024'({64'h8000_0000});
cfg.CachedRegionLength = 1024'({64'h4000_0000});
```

Adaptar el ancho de los campos si cambió el tipo de configuración. La regla define qué direcciones admiten caché. Los programas controlan también los CSR de I-cache y D-cache. HP0 no garantiza coherencia automática entre el CVA6 y el PS. Conservar la secuencia de publicación de resultados de cada programa y comprobar los datos desde el PS. Una escritura visible únicamente en D-cache puede dejar a XSDB leyendo un resultado anterior.

### Reset, observabilidad y arranque

1. `pl_resetn0` mantiene el sistema en reset durante la preparación del PS. En el XSA original corresponde a GPIO banco 5, bit 31, EMIO95. Verificar ese mapeo antes de reutilizar las escrituras de XSDB. La lógica de reset del sistema sincroniza la liberación. VIO permite pedir un reset adicional sin reiniciar la DDR. Esperar a que AXI esté inactivo.
2. Se incorporaron `kr260_axi_ila` y `kr260_reset_vio`. El ILA permite observar direcciones, datos, IDs, respuestas y reset. Regenerar los XCI y revisar las conexiones contra el top. Usar BIT y LTX de la misma implementación.
3. Primero se usó una ROM de prueba generada desde `FPGA/src/bootrom/kr260_memory_test/memory_test.S`. El diseño final instancia `bootrom` de `corev_apu/bootrom/bootrom.sv`, que salta a `0x80000000`. Comprobar el módulo elaborado aunque siga apareciendo el define antiguo. El programa de memoria pasó a `FPGA/software/kr260_ps_boot/programas/memory_test_ddr.S`, con `programa.ld` y Makefile propios.
4. Se exportó el XSA y se adaptó el FSBL para mantener al CVA6 en reset mientras inicializa el PS y la DDR. Revisar `scripts/export_hardware.tcl`, `scripts/patch_fsbl.py` y `src/kr260_fsbl_reset.h` bajo `FPGA/software/kr260_ps_boot`. Aplicar el parche sobre fuentes generadas en el build. Si cambia el hardware, regenerar el FSBL y revisar los PC y registros de control que esperan los scripts.
5. En arranque JTAG exclusivo, preparar el PS, programar la PL y **después** ejecutar el FSBL en A53 #0. Comprobar reloj, estado y reset. Escribir configuración y datos, cargar el binario RISC-V con `dow -data`, releerlo y comparar. Liberar el GPIO solo si coincide. Leer el buzón y validar la salida. [Secuencia manual y scripts XSDB](./README.md).

### Cambios internos del procesador

El diff entre las dos revisiones de Git identifica cuatro archivos dentro de `core`.

| Archivo | Cambio realizado | Qué hacer en la versión de Fran |
|---|---|---|
| `core/frontend/btb.sv` | Se quitó una instancia auxiliar `unread` sobre `vpc_i`. | Comprobar si esa dependencia sigue generando problemas. Se conservó la lógica del predictor. |
| `core/frontend/instr_queue.sv` | Se quitaron dos auxiliares `unread` sobre máscaras y posiciones de FIFO. | Mantener la implementación de Fran si elabora correctamente. |
| `core/include/ariane_pkg.sv` | `LAT_CONV` pasó de 2 a 3 en CAST3. | Conservar por separado la latencia de reducción y revisar cómo consume el parámetro su wrapper. |
| `core/cvfpu/src/fpnew_cast_multi.sv` | Se ajustó el reparto de registros y la generación de resultados enteros, con extensión por formato y signo. | Comparar el módulo completo en el commit `9c333f3fe`. Verificar la interfaz, valid/ready, flush, conversiones y redondeo antes de trasladar los cambios. |

CAST3 se introdujo para cerrar timing de las conversiones. No garantiza 100 MHz con otra FPU. En `gem5_config_CVA6/gem5/gem5_config_CVA6.py` también se cambió la latencia de FloatCvt de 2 a 3, manteniendo issueLat en 1. Si se utiliza el modelo de Manu, sincronizarlo con el diseño que se mida.

## 4. Orden recomendado para el nuevo porteo

- [ ] **Fijar la base.** Guardar SHA de Fran, estado de los submódulos y comando de simulación. Ejecutar su prueba de reducción antes de modificar interfaces. Conservar su configuración, decoder, FPU y lista de fuentes. Verificar que se compilen los módulos de reducción y que haya un único paquete de configuración activo.
- [ ] **Elaborar el sistema.** Incorporar soporte de placa y wrappers. Resolver diferencias de puertos y tipos desde el RTL de Fran. Verificar mapa de memoria, ROM y reset. Revisar `kr260_address_tb.sv`, lint y síntesis temprana. Guardar un commit separado de integración.
- [ ] **Integrar el PS.** Validar el BD, generar wrapper e IP, confirmar top, reloj y HP0. Comprobar primero escrituras y lecturas sin caché, IDs, respuesta OKAY y ausencia de transacciones mientras se carga el programa.
- [ ] **Cerrar timing.** Obtener un reporte inicial del diseño de Fran. Si las conversiones son críticas, evaluar CAST3 en un commit separado. Revisar setup, hold, ancho de pulso, ruteo, DRC, relojes y caminos sin restricción. Repetir la implementación tras cualquier cambio de RTL.
- [ ] **Validar en placa.** Generar BIT, LTX, XSA y FSBL compatibles. Revisar rutas, hashes y comprobaciones específicas de la imagen anterior en [board.tcl](./prueba_placa_caches/board.tcl). Mantener intacto el paquete de referencia. Ejecutar DDR, cachés, FPU y matrices.
- [ ] **Medir la reducción.** Comparar software convencional y VFREDSUM en la misma plataforma, con iguales entradas, precisión, frecuencia y política de cachés. Registrar orden de suma, redondeo, banderas y tolerancia. La prueba FP32 de matrices no acredita la operación FP16 de Fran.

## 5. Evidencia para comparar

Los [registros de placa del 27/11](./prueba_placa_caches/evidencia/) son posteriores a los avisos de hardware pendiente del paquete inicial. La siguiente tabla resume resultados históricos. Repetirlos en la nueva versión.

| Prueba | Referencia anterior |
|---|---|
| DDR | Barrido de 1 GiB con PASS_DDR_1GIB. |
| I-cache | Control apagada y PASS_ICACHE_4VIAS encendida. |
| D-cache | Modos 1 y 3 con PASS_DDR en ambos. |
| FPU | PASS_FPU, 25/25 casos. |
| Matrices FP32 | PASS_MATMUL en ambos modos. Seis multiplicaciones de 64 × 64 por modo. Mediana de las últimas cinco de 16.352.121 ciclos con I-cache y 2.421.399 con ambas. |

El [reporte de timing](./paquete_ddr_100mhz/reportes/result.json) registra WNS y WHS de 0,000 ns, sin extremos fallidos de setup ni hold. También lista 75 extremos internos sin restricción. Revisar su cobertura en el nuevo diseño y documentar las excepciones. El margen publicado es ajustado. No usar el rendimiento histórico como umbral de corrección.

## 6. Cómo recuperar cada cambio

Desde el repositorio de Ignacio, estos comandos son de consulta. El primero excluye los cambios locales sin commit.

```bash
git diff 8ce73cb49 cc43e91e9 -- Makefile core corev_apu/fpga
git show 0cea68d81 -- corev_apu/fpga
git show df6b05123 -- corev_apu/fpga
git show 9c333f3fe -- core gem5_config_CVA6
git show 793c70103 -- corev_apu/fpga
git show de0381410 -- corev_apu/fpga/software
git show ca77f4867 -- corev_apu
```

Los hitos corresponden a BRAM y reset, integración DDR, CAST3, reloj, arranque del PS y ROM mínima. Para recuperar la política de caché posterior, consultar el diff externo de la sección 1. Los archivos generados de Vivado, las capturas y los resultados del diseño anterior sirven como evidencia. Generar productos nuevos para el diseño de Fran.

## Apéndice · Inventario para revisar el porteo

87 rutas de hardware, compilación, software, modelo y archivos auxiliares del diff de Git. Incluye prototipos. A indica alta y M indica modificación. El commit identifica el último cambio de cada ruta dentro del período. La política cacheable posterior está fuera de este inventario.

| Estado | Archivo | Último cambio |
|---|---|---|
| M | `.gitignore` | [793c70103](https://github.com/ignaciofalchini/CVA6/commit/793c70103749fc0fc033b5de34bb1064c55f8081) |
| M | `Makefile` | [b74d07155](https://github.com/ignaciofalchini/CVA6/commit/b74d07155b959eb33c9e04a9f6bb709601448e6d) |
| M | `core/cvfpu/src/fpnew_cast_multi.sv` | [9c333f3fe](https://github.com/ignaciofalchini/CVA6/commit/9c333f3fe20ec8b3feb5183055c12f581ec76928) |
| M | `core/frontend/btb.sv` | [d166aa84e](https://github.com/ignaciofalchini/CVA6/commit/d166aa84e8e736b8567f3c49428a67a1c2e399a4) |
| M | `core/frontend/instr_queue.sv` | [d166aa84e](https://github.com/ignaciofalchini/CVA6/commit/d166aa84e8e736b8567f3c49428a67a1c2e399a4) |
| M | `core/include/ariane_pkg.sv` | [9c333f3fe](https://github.com/ignaciofalchini/CVA6/commit/9c333f3fe20ec8b3feb5183055c12f581ec76928) |
| A | `corev_apu/fpga/.gitignore` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| M | `corev_apu/fpga/Makefile` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ariane_kr260_debug/.gitignore` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.srcs/sources_1/bd/ariane_kr260_ps_bd/ariane_kr260_ps_bd.bd` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.srcs/sources_1/bd/ariane_kr260_ps_bd/ip/ariane_kr260_ps_bd_axi_bram_ctrl_0_1/ariane_kr260_ps_bd_axi_bram_ctrl_0_1.xci` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.srcs/sources_1/bd/ariane_kr260_ps_bd/ip/ariane_kr260_ps_bd_blk_mem_gen_0_0/ariane_kr260_ps_bd_blk_mem_gen_0_0.xci` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.srcs/sources_1/bd/kr260_ps_ddr_bd/ip/kr260_ps_ddr_bd_zynq_ultra_ps_e_0_0/kr260_ps_ddr_bd_zynq_ultra_ps_e_0_0.xci` | [793c70103](https://github.com/ignaciofalchini/CVA6/commit/793c70103749fc0fc033b5de34bb1064c55f8081) |
| A | `corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.srcs/sources_1/bd/kr260_ps_ddr_bd/kr260_ps_ddr_bd.bd` | [793c70103](https://github.com/ignaciofalchini/CVA6/commit/793c70103749fc0fc033b5de34bb1064c55f8081) |
| A | `corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.xpr` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/constraints/kr260.xdc` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/ip/kr260_debug/.gitignore` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ip/kr260_debug/kr260_axi_ila/kr260_axi_ila.xci` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/ip/kr260_debug/kr260_reset_vio/kr260_reset_vio.xci` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/scripts/archive_timing_results.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/check_kr260_ddr_rtl.tcl` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/scripts/codex_run_synth.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/create_kr260_debug_ips.tcl` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/scripts/create_kr260_ps_ddr_bd.tcl` | [fde854d55](https://github.com/ignaciofalchini/CVA6/commit/fde854d55737289f0a05d078cb45798e85510394) |
| A | `corev_apu/fpga/scripts/inspect_kr260_ps_interfaces.tcl` | [e9fe92486](https://github.com/ignaciofalchini/CVA6/commit/e9fe92486bf459af7cf5066a6b25890f9ee449a8) |
| A | `corev_apu/fpga/scripts/launch_project_gui.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/prepare_kr260_ddr.tcl` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/scripts/prepare_timing_sweep.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| M | `corev_apu/fpga/scripts/prologue.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| A | `corev_apu/fpga/scripts/report_synthesis_checkpoint.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/run_kr260_debug_synth.tcl` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/scripts/run_kr260_lint.tcl` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/scripts/run_kr260_synth_2.tcl` | [b74d07155](https://github.com/ignaciofalchini/CVA6/commit/b74d07155b959eb33c9e04a9f6bb709601448e6d) |
| A | `corev_apu/fpga/scripts/run_kr260_system_synth.tcl` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/scripts/select_kr260_memory_test_bootrom.tcl` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/scripts/setup_project_only.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/timing_matrix.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/timing_matrix_project.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/timing_night.py` | [cc43e91e9](https://github.com/ignaciofalchini/CVA6/commit/cc43e91e98d4bc6519d2064ac2dc1ede2a9cf78a) |
| A | `corev_apu/fpga/scripts/timing_sweep.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/timing_sweep.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/timing_sweep_service.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/scripts/use_kr260_top.tcl` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/scripts/verificar_kr260_pre_synth.tcl` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/software/kr260_ps_boot/.gitignore` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/programas/.gitignore` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/software/kr260_ps_boot/programas/Makefile` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/software/kr260_ps_boot/programas/memory_test_ddr.S` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/software/kr260_ps_boot/programas/programa.ld` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/software/kr260_ps_boot/scripts/export_hardware.tcl` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/scripts/patch_fsbl.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/src/kr260_boot.c` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/src/kr260_boot.h` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/src/kr260_fsbl_reset.h` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/src/main.c` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/software/kr260_ps_boot/tests/test_boot.c` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/src/ariane_kr260.sv` | [ca77f4867](https://github.com/ignaciofalchini/CVA6/commit/ca77f4867e3c415c24cce6f39d5add8a21500e99) |
| A | `corev_apu/fpga/src/ariane_kr260_system.sv` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| M | `corev_apu/fpga/src/ariane_xilinx.sv` | [d166aa84e](https://github.com/ignaciofalchini/CVA6/commit/d166aa84e8e736b8567f3c49428a67a1c2e399a4) |
| M | `corev_apu/fpga/src/bootrom/.gitignore` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/src/bootrom/bootrom_64.sv` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/src/bootrom/kr260_memory_test/.gitignore` | [0cea68d81](https://github.com/ignaciofalchini/CVA6/commit/0cea68d81b1f048abe7c5987cc1200b242da68e9) |
| A | `corev_apu/fpga/src/bootrom/kr260_memory_test/Makefile` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/src/bootrom/kr260_memory_test/bootrom_kr260_memory_test.sv` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/src/bootrom/kr260_memory_test/linker.lds` | [eb8d19ffb](https://github.com/ignaciofalchini/CVA6/commit/eb8d19ffb18747fd76c0aea26aac525c735e11e9) |
| A | `corev_apu/fpga/src/bootrom/kr260_memory_test/memory_test.S` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/src/kr260_addr_pkg.sv` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/src/kr260_top.sv` | [df6b05123](https://github.com/ignaciofalchini/CVA6/commit/df6b05123b268768c0f9db50b0efc1e2fc2d3b3c) |
| A | `corev_apu/fpga/tests/check_ddr_bootrom.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/kr260_address_tb.sv` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/test_synthesis_clock_recovery.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/test_timing_evidence.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/test_timing_matrix_recovery.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/test_timing_night.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/test_timing_search.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| A | `corev_apu/fpga/tests/test_timing_sweep_recovery.py` | [de0381410](https://github.com/ignaciofalchini/CVA6/commit/de0381410dee0310e511782f417bd695144e9451) |
| M | `corev_apu/fpga/xilinx/xlnx_axi_clock_converter/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_axi_dwidth_converter/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_axi_dwidth_converter_dm_master/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_axi_dwidth_converter_dm_slave/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_axi_gpio/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_axi_quad_spi/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_clk_gen/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_ila/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_mig_7_ddr3/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `corev_apu/fpga/xilinx/xlnx_protocol_checker/tcl/run.tcl` | [cd7ab5517](https://github.com/ignaciofalchini/CVA6/commit/cd7ab551783cdcbfc4c5f6fd954924c34074f14a) |
| M | `gem5_config_CVA6/gem5/gem5_config_CVA6.py` | [9c333f3fe](https://github.com/ignaciofalchini/CVA6/commit/9c333f3fe20ec8b3feb5183055c12f581ec76928) |
