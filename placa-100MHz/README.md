# KR260 · Versión validada el 27/11/2026

Para volver a analizar los nueve registros sin placa, ejecutá `python3 verificar_evidencia.py` desde esta carpeta con Python 3 y tclsh. El verificador trabaja sobre copias temporales y compara los resultados con los originales.

[Guía del porteo](Porteo_CVA6_KR260.md) · [Timing](paquete_ddr_100mhz/reportes/result.json) · [Evidencias](prueba_placa_caches/evidencia/) · [Release](https://github.com/ignaciofalchini/CVA6/releases/tag/kr260-100mhz-v1.0)

Desde la raíz del clon, recuperar los binarios de placa y los checkpoints antes de usar XSDB. Requiere GitHub CLI, Python 3 y Linux.

```bash
cd placa-100MHz
gh release download kr260-100mhz-v1.0 -R ignaciofalchini/CVA6 -p kr260-100mhz.tar.gz
sha256sum -c SHA256SUMS.release && tar xzf kr260-100mhz.tar.gz
python3 prueba_placa_caches/verificar_archivos.py
```

Detenerse ante cualquier error. Antes de abrir XSDB o Vivado, definir en la terminal `export KR260_JTAG_SERIAL=SERIE_DEL_CABLE` con la serie real del cable reservado. La edición publicada conserva la selección por serie y verifica los hashes del paquete y del ensayo sin depender de la copia privada de noviembre. Los binarios, buzones y resultados de las pruebas se mantienen sin cambios. Las rutas absolutas de los registros históricos corresponden a la máquina de laboratorio.

**Implementación de referencia.** El proyecto raíz conserva el XPR base. Los BD y XCI del PS corresponden a la campaña. El XPR usado en esa corrida queda como registro en [config/campana.xpr.txt](config/campana.xpr.txt). La automatización histórica en code/ y hooks/ usa directorios externos y rutas locales. No ejecutarla directamente sobre el archivo de evidencias. Para reconstruir en una copia separada, revisar las etapas de [run_ddr.tcl](code/run_ddr.tcl), crear el conjunto ddr_c100 con [la restricción de 10 ns](config/synth_100mhz.xdc) solo para síntesis y usar la restricción del PS para implementación. La síntesis fue Vivado Synthesis Defaults y la implementación Performance_ExploreWithRemap con reference/cast3_cerrado.dcp. Ver [opciones del run](paquete_ddr_100mhz/reportes/run_settings.txt). El DCP dentro del paquete es el resultado final. Los avisos de hardware pendiente en el manifiesto y el LEEME del paquete son del 13/11, anteriores a las pruebas. El registro de las pruebas está en la carpeta de evidencia.

Para continuar con la guía, volver a la raíz del clon con `cd ..` y activar Vitis 2026.1 en la terminal.

# KR260 · Aprender XSDB con el CVA6 a 100 MHz

**Empezá por entender una lectura.** Cuando escribís `mrd 0x83ffff018 1`, le pedís a XSDB que lea **una palabra de 32 bits** en una dirección de memoria. En nuestra prueba de matrices, el CVA6 deja ahí el estado de ejecución. Esta es una lectura de ejemplo, para interpretar ahora y repetir en el paso 7, después de arrancar el CVA6.

```text
xsdb% mrd 0x83ffff018 1
83FFFF018: 00000001
```

A la izquierda de los dos puntos está **dónde leíste**. A la derecha está **qué encontraste**. Ese 1 significa que el programa terminó. Todavía hay que comparar las matrices.

- **Para aprender desde cero**, seguí los pasos 1 a 7 en orden. Vas a hacer a mano lo que hace [jtag.tcl de matrices](benchmark_matmul/jtag.tcl) junto con [board.tcl](prueba_placa_caches/board.tcl).
- **Para practicar solo memoria**, si ya completaste el paso 4 y el CVA6 sigue en reset, hacé el ejercicio del paso 5. Podés parar ahí.
- **Para repetir las pruebas automáticamente**, al final están los pasos 8 y 9 con los scripts del proyecto. Elegí un recorrido por sesión.

> **En placa real:** los pasos manuales reinician el PS, programan la FPGA y sobrescriben memoria. Usá exclusivamente la KR260 de este proyecto en arranque JTAG, sin Linux ni otro usuario trabajando en la placa. Los registros y direcciones corresponden al paquete cacheable del 27/11/2026. Ejecutá **un bloque por vez**. Si aparece un error o un valor inesperado, detenete. En una consola interactiva las líneas siguientes pueden ejecutarse aunque una anterior haya fallado.

## 1. Abrir la terminal correcta

Conectá alimentación y USB-JTAG, encendé la placa y cerrá Hardware Manager y otras sesiones de depuración. En **Linux**, ubicá los archivos y abrí XSDB.

```bash
cd placa-100MHz
ls paquete_ddr_100mhz
ls benchmark_matmul
xsdb
```

Cuando aparece **xsdb%**, ya estás en el depurador. Desde ahora los bloques son Tcl. No copies el indicador. Si abriste XSDB desde otra carpeta, el primer comando te ubica en la correcta.

```tcl
pwd
pwd
file exists benchmark_matmul/matmul.bin
```

Esperá un 1. La ruta larga que termina en campana_caches_100MHz_20261113 es la misma carpeta. Para consultar la ayuda integrada, probá `help mrd` o `help dow`.

**Tres archivos distintos.** El .bit configura el circuito de la PL. El .elf contiene el programa de arranque para el ARM y sus direcciones de carga. El .bin contiene las instrucciones RISC-V y los datos iniciales. Como son bytes crudos, al cargarlo indicamos la dirección.

## 2. Conectar e identificar a quién le hablamos

```tcl
connect
after 4000
targets
```

connect abre la comunicación con hw_server. after espera milisegundos. targets enumera destinos. Buscá **PSU** y **Cortex-A53 #0**. Si hoy el PSU tiene ID 2, `targets 2` lo selecciona. En otra sesión puede cambiar. Para evitar adivinar, seleccioná por nombre y verificá el cable como hace el script.

```tcl
set psu [targets -target-properties -filter {name == "PSU"}]
set arm [targets -target-properties -filter {name == "Cortex-A53 #0"}]
foreach lista [list $psu $arm] {
    if {[llength $lista] != 1} {error "El destino no es único"}
    if {[dict get [lindex $lista 0] jtag_cable_serial] ne "$::env(KR260_JTAG_SERIAL)"} {error "Cable distinto del esperado"}
}
```

En Tcl, `set` guarda un valor, `$psu` recupera ese valor y los corchetes ejecutan una orden para usar su salida. El bloque anterior consulta propiedades. Si ambas comprobaciones pasaron, seleccioná el PSU.

```tcl
targets [dict get [lindex $psu 0] target_id]
targets
```

El asterisco debe señalar el PSU. **Si solo querías reconocer los destinos**, podés terminar con `disconnect` y `exit` sin reprogramar nada.

## 3. Preparar el PS y configurar la FPGA

Antes de modificar la placa, reproducí los controles locales de integridad. Este verificador Python solo lee archivos. No programa la placa. La segunda comprobación valida el binario concreto de matrices.

```tcl
puts [exec python3 -B prueba_placa_caches/verificar_archivos.py]
set image benchmark_matmul/matmul.bin
set bytes [file size $image]
set digest [lindex [exec sha256sum -- $image] 0]
set f [open "$image.sha256" r]
set esperado [lindex [read $f] 0]
close $f
if {$digest ne $esperado || $bytes == 0 || $bytes % 4 != 0} {error "Revisar matmul.bin"}
puts "$bytes bytes"
```

Esperá PASS de integridad y 33.344 bytes para la versión ensayada. Ahora vienen dos escrituras a **registros de control del PS**. A diferencia de una dirección de RAM, cambiar esos bits tiene efectos sobre el hardware. Son los ajustes de arranque de esta KR260. No uses esas direcciones para practicar valores arbitrarios.

```tcl
mwr 0xffca0010 0
mwr 0xff5e0200 0x0100
rst -system
after 4000
fpga -f paquete_ddr_100mhz/kr260_top.bit
after 3000
```

rst -system reinicia el sistema. fpga -f configura la lógica programable. El CVA6 ya está implementado y permanece en reset mientras preparamos la memoria.

## 4. Ejecutar el FSBL en el ARM

Volvé a consultar el A53 después del reset. Confirmá que sigue siendo el único destino con ese nombre y el mismo cable.

```tcl
set arm [targets -target-properties -filter {name == "Cortex-A53 #0"}]
if {[llength $arm] != 1 || [dict get [lindex $arm 0] jtag_cable_serial] ne "$::env(KR260_JTAG_SERIAL)"} {error "Revisar A53 y cable"}
```

```tcl
targets [dict get [lindex $arm 0] target_id]
rst -processor
after 1500
dow -force paquete_ddr_100mhz/kr260_fsbl_100mhz_patched.elf
con
after 15000
stop
rrd pc
mrd 0xffd80060 1
```

- **rst -processor** reinicia el núcleo seleccionado. **dow** carga el ELF. **con** deja correr al ARM para inicializar la DDR y los relojes. **stop** lo detiene después de 15 segundos.
- **rrd pc** lee un registro interno del procesador, el contador de programa. Para este ELF debe ser 0xFFFC85EC o 0xFFFC85F0.
- **mrd** lee una dirección del mapa de memoria. En 0xFFD80060 se espera 00000000. Si cualquiera de las dos comprobaciones falla, no continúes.

Con ambos valores correctos, reiniciá el A53 y comprobá los nueve registros de preparación. Este bloque reproduce el control de board.tcl. La máscara selecciona solo los bits que nos interesan. Lo guardamos como una función local para poder repetirlo justo antes de liberar el CVA6.

```tcl
rst -processor
after 1500
proc revisar_placa {} {
    foreach {dir mascara esperado} {
        0xff5e00c0 0x013f3f07 0x01010a00
        0xffca3010 8 8
        0xfd070004 7 1
        0xfd080030 0xffffffff 0x80004fff
        0xff0a0054 0x80000000 0
        0xff0a0344 0x80000000 0x80000000
        0xff0a0348 0x80000000 0x80000000
        0xfd380000 3 1
        0xfd380014 3 1
    } {
        set valor [lindex [mrd -value $dir 1] 0]
        if {($valor & $mascara) != $esperado} {error "Preparación inválida en $dir"}
    }
    puts "Preparación correcta. CVA6 en reset."
}
revisar_placa
```

## 5. Ejercicio corto · Leer, escribir y volver a leer

Estamos en el A53, con la DDR lista y el CVA6 en reset. Vamos a usar la palabra que el propio ensayo reserva para seleccionar el modo de caché. Primero mirá qué contiene.

```tcl
mrd 0x83fffe000 1
```

El valor inicial puede ser viejo. Escribí el modo 3 y comprobá si quedó guardado.

```tcl
mwr 0x83fffe000 3
mrd 0x83fffe000 1
```

```text
83FFFE000: 00000003
```

**La diferencia clave** está en el segundo argumento. En mwr el 3 es el **dato** que guardás. En mrd el 1 es la **cantidad de palabras** que querés leer. Todavía no cambiaste las cachés. El programa RISC-V leerá el valor al arrancar y configurará sus registros CSR.

```tcl
mrd 0x83fffe000 4
```

Acabás de leer 16 bytes. Con el ancho predeterminado de 32 bits, cada palabra ocupa 4 bytes. Las direcciones terminan en E000, E004, E008 y E00C. El primer valor debe ser 3. Los otros tres aún no se inicializaron en esta sesión. Para obtener solo el número y compararlo en Tcl, usá lo siguiente.

```tcl
set leido [lindex [mrd -value 0x83fffe000 1] 0]
if {$leido != 3} {error "El modo no coincide"}
```

**Probá vos.** Escribí 1 en esa misma dirección y releela. ¿Qué debería aparecer? Si seguís con matrices, el paso 6 vuelve a escribir 3. Si terminás acá, cerrá XSDB con exit. La placa queda configurada con el CVA6 en reset.

## 6. Cargar el programa de matrices y comprobar la copia

Reservá una carpeta nueva y prepará el buzón. El **modo** 3 activa ambas cachés, el 1 solo I-cache. El **nonce** es un identificador de esta corrida para distinguirla de resultados viejos. Lo dividimos en dos palabras de 32 bits.

```tcl
set modo 3
set nonce [clock microseconds]
set folder [file normalize prueba_placa_caches/evidencia/matmul_manual_${nonce}_m${modo}]
if {[file exists $folder]} {error "Ya existe la carpeta de evidencia"}
file mkdir $folder
mwr 0x83ffff000 0 48
mwr 0x83fffe000 $modo
mwr 0x83fffe004 0
mwr 0x83fffe008 [expr {$nonce & 0xffffffff}]
mwr 0x83fffe00c [expr {($nonce >> 32) & 0xffffffff}]
mrd 0x83fffe000 4
```

En `mwr 0x83ffff000 0 48`, el tercer argumento repite el cero 48 veces. Son 192 bytes de buzón. Fijate en la diferencia entre **E000** para configuración y **F000** para resultados.

```tcl
dow -data $image 0x800000000
mrd 0x800000000 4
```

En el binario de noviembre, las cuatro primeras palabras son **30405073, 30047073, 000C0437, FFF4041B**. Son instrucciones codificadas. El PS escribe en 0x800000000 y el CVA6 ve esa misma posición en 0x80000000. Cuidado con el cero de diferencia.

Para comprobar todos los bytes, guardá una lectura binaria en la PC y comparala con el original. Dividimos por cuatro porque mrd recibe palabras y file size devuelve bytes.

```tcl
set copia [file join $folder programa_releido.bin]
mrd -bin -file $copia 0x800000000 [expr {$bytes / 4}]
if {[lindex [exec sha256sum -- $copia] 0] ne $digest} {error "La copia en DDR difiere"}
puts "Copia verificada"
```

Solo si coincide, guardá los datos que necesita el analizador y repetí los controles de preparación.

```tcl
set f [open [file join $folder sesion.json] {WRONLY CREAT EXCL}]
puts $f [format {{"nonce":%d,"modo":%d,"sha256":"%s"}} $nonce $modo $digest]
close $f
revisar_placa
```

## 7. Arrancar el CVA6 y comprobar el resultado

**Solo si la copia coincide y revisar_placa confirmó el reset**, liberalo por GPIO. Esto inicia el CVA6. El con del paso 4 arrancaba el A53.

```tcl
mwr 0xff0a002c 0x7fff8000
mrd 0xff0a0054 1
```

El bit 31 debe estar en uno. En una palabra de ocho dígitos hexadecimales, el primer dígito tiene que estar entre 8 y F. Si no lo está, detenete. Ahora hacé la lectura del comienzo de la guía.

```tcl
mrd 0x83ffff018 1
```

El estado está a 0x18 bytes del inicio del buzón. **0** significa pendiente. Repetí la lectura durante un máximo de 30 segundos. **1** significa terminado. Cualquier otro valor requiere revisar el buzón. El script automatiza esta espera consultando cada 250 ms.

```tcl
mrd 0x83ffff000 24
mrd -bin -file [file join $folder mailbox.bin] 0x83ffff000 48
puts $folder
```

La primera línea muestra 24 palabras en pantalla. La segunda guarda las 48 que necesita el analizador. Si el estado no llegó a 1, conservá esta evidencia y detenete. Con estado 1, recuperá las seis matrices y comparalas con la referencia.

```tcl
mrd -bin -file [file join $folder resultados_fp32.bin] 0x800100000 24576
puts [exec python3 -B benchmark_matmul/analizar.py $folder]
```

Esperá **PASS_MATMUL**. Cada matriz tiene 64 × 64 elementos FP32. Seis matrices suman 24.576 palabras. El analizador verifica los datos, la identidad de la sesión, el modo, los CSR y las banderas de la FPU. Para terminar usá `exit`. Si repetís la prueba, usá una sesión y una carpeta nuevas.

## 8. Alternativa automática · Matrices con el script

En una sesión nueva, abrí XSDB desde la carpeta del paso 1. No ejecutes connect ni los pasos manuales. El procedimiento se ocupa de todo, incluido el reinicio de la placa.

**Dentro de XSDB**, copiá este bloque para correr con ambas cachés habilitadas.

```tcl
source benchmark_matmul/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
matbench::probar ${tag}_m3 3
```

- **source** carga el archivo Tcl y define las funciones. Todavía no toca la placa.
- **set tag** crea una etiqueta con fecha y hora. El script conserva cada corrida y rechaza etiquetas repetidas. Si elegís una a mano, usá letras, números, guiones o guiones bajos.
- **matbench::probar** inicia el ensayo. Recibe una etiqueta y un modo. El sufijo _m3 solo ayuda a identificar la carpeta. El último 3 es el que selecciona las cachés.

**Dos avisos del código compartido.** Al cargar el script puede aparecer «Usar icache4::probar». Durante el arranque también puede aparecer «EJECUTAR rrd pc» y una sugerencia de cacheprobe::cargar. Los cinco procedimientos ::probar de esta guía comprueban el PC y continúan automáticamente. Dejalos terminar. No escribas esos comandos adicionales ni ejecutes otra prueba en paralelo.

**Qué esperar.** Hay esperas de varios segundos durante el arranque. Buscá la ruta de evidencia y el resultado final PASS_MATMUL. Un PASS inicial de integridad o una línea de FSBL por sí solos no confirman el cálculo. Ante cualquier error, guardá el mensaje y consultá la sección «Si algo falla».

**Para comparar sin D-cache**, una vez finalizada la primera corrida escribí exit en XSDB. Desde la misma terminal volvé a abrir el ejecutable del paso 1. En esa sesión nueva corré lo siguiente.

```tcl
source benchmark_matmul/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
matbench::probar ${tag}_m1 1
```

El modo 1 mantiene I-cache activa y apaga D-cache. El modo 3 activa ambas. La comparación aísla el efecto de la caché de datos.

## 9. Alternativa automática · Otras pruebas

Usá **una sesión nueva por corrida**. En cada bloque ejecutá las tres líneas. Para comparar modos repetí el bloque en otra sesión cambiando el sufijo y el número final. Los procedimientos son funciones de nuestro proyecto, no comandos incorporados de XSDB.

### FPU · Conversiones, FMA y producto escalar

```tcl
source prueba_fpu/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
fputest::probar $tag
```

Carga [fpu.bin](prueba_fpu/fpu.bin). Esperá PASS_FPU y 25 de 25 casos correctos. [Detalles de FPU](prueba_fpu/README.md).

### I-cache · Cuatro vías

```tcl
source prueba_icache_4vias/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
icache4::probar ${tag}_m1 1
```

Carga [icache4.bin](prueba_icache_4vias/icache4.bin). Esperá PASS_ICACHE_4VIAS. Para el control usá `icache4::probar ${tag}_m0 0`. El resultado es CONTROL_SIN_ICACHE_OK. La D-cache queda apagada en ambos modos. [Detalles de I-cache](prueba_icache_4vias/README.md).

### D-cache · Lecturas repetidas y escrituras

```tcl
source prueba_dcache/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
dcache::probar ${tag}_m3 3
```

Carga [dcache.bin](prueba_dcache/dcache.bin). Para el control usá `dcache::probar ${tag}_m1 1`. El analizador llama PASS_DDR al éxito de esta prueba. [Detalles de D-cache](prueba_dcache/README.md).

### DDR · Barrido de la ventana de 1 GiB

**Prueba destructiva para el contenido de la DDR.** Comprueba dos patrones y reserva 12 KiB de la ventana. El programa puede tardar varios minutos. El script informa el progreso y espera hasta 10 minutos antes del muestreo final.

```tcl
source prueba_ddr_1GiB/jtag.tcl
set tag [clock format [clock seconds] -format %Y%m%d_%H%M%S]
ddr1g::probar $tag
```

Carga [barrido.bin](prueba_ddr_1GiB/barrido.bin). Esperá PASS_DDR_1GIB y cero errores del CVA6 y del PS. [Detalles de DDR](prueba_ddr_1GiB/README.md).

## Referencia rápida de comandos

**Referencia para estudiar.** Los comandos de la tabla son ejemplos aislados del flujo. Para ejecutar la prueba completa usá los bloques anteriores, que además verifican el cable, el reloj, la DDR, los registros de control y la imagen cargada.

| Comando | Función en este proyecto |
|---|---|
| `help dow` | Consulta la ayuda de un comando. |
| `pwd` y `cd` | Muestran o cambian la carpeta desde la que se resuelven las rutas relativas. |
| `connect` | Conecta XSDB al servidor de hardware que gestiona JTAG. |
| `targets` | Enumera los destinos. Los identificadores pueden cambiar entre sesiones. |
| `targets 5` | Selecciona el ID 5 solo si corresponde al destino buscado. Nuestros scripts seleccionan por nombre y verifican el número de serie. |
| `rst -system` | Reinicia el sistema desde el PSU tras preparar los registros de control. |
| `fpga -f paquete_ddr_100mhz/kr260_top.bit` | Configura la lógica programable con el circuito que contiene el CVA6. |
| `rst -processor` | Reinicia el núcleo seleccionado, en nuestro caso Cortex-A53 #0. |
| `dow -force paquete_ddr_100mhz/kr260_fsbl_100mhz_patched.elf` | Carga el FSBL de ARM según las direcciones del ELF. En este flujo se usa la opción de descarga forzada. |
| `con` | Reanuda el A53 para que ejecute el FSBL e inicialice el sistema. |
| `after 15000` | Espera 15 segundos. El argumento se expresa en milisegundos. |
| `stop` y `rrd pc` | Detienen el A53 y consultan su contador de programa. |
| `mwr 0x83fffe000 3` | Escribe la palabra de modo que después leerá el programa RISC-V para configurar las cachés. |
| `dow -data benchmark_matmul/matmul.bin 0x800000000` | Copia los bytes del programa RISC-V y sus entradas a la DDR desde el lado del PS. |
| `mrd 0x800000000 4` | Lee cuatro palabras de 32 bits. El script relee y compara el binario entero antes de arrancar. |
| `mrd 0x83ffff000 24` | Permite inspeccionar las primeras 24 palabras del buzón. Cada ensayo guarda la cantidad que necesita. |
| `disconnect` y `exit` | Desconectan el servidor o cierran XSDB, respectivamente. |

El [script común](prueba_placa_caches/board.tcl) prepara el sistema. El [script de matrices](benchmark_matmul/jtag.tcl) comprueba el FSBL, prepara el buzón, carga [matmul.bin](benchmark_matmul/matmul.bin), verifica la copia y libera el reset del CVA6 mediante GPIO. La BootROM salta al inicio de la DDR. **El comando con de este flujo ejecuta el FSBL en ARM. El CVA6 arranca al liberar su reset.**

### Direcciones que conviene recordar

| Dirección | Quién la ve y qué significa |
|---|---|
| `0x800000000` | Inicio del programa desde el PS, usado por XSDB |
| `0x80000000` | La misma ubicación vista por el CVA6, con un cero menos |
| `0x83FFFE000` | Configuración de la prueba vista por el PS |
| `0x83FFFF000` | Inicio del buzón de resultados visto por el PS |
| `0x83FFFF018` | Estado que consultan los scripts mientras esperan la finalización |

## Cómo leer los resultados

Cada corrida crea una carpeta en [prueba_placa_caches/evidencia](prueba_placa_caches/evidencia/). Para matrices empieza con matmul_ y sigue con tu etiqueta. Abrí resultado.json, o resultado.txt para I-cache. Conservá también la sesión, programa_releido.bin y mailbox.bin. En matrices, resultados_fp32.bin guarda las salidas. [Método y código del benchmark](benchmark_matmul/README.md).

**Referencia medida el 27/11/2026.** Se multiplicaron matrices FP32 de 64 × 64 seis veces por modo. El analizador comprobó 4.096 elementos por ejecución. Se separó la primera corrida y se tomó la mediana de las cinco siguientes.

| Modo | Ciclos en caliente | Tiempo a 100 MHz |
|---|---:|---:|
| [1 · Solo I-cache](prueba_placa_caches/evidencia/matmul_20261127_r1_m1/resultado.json) | 16.352.121 | 163,52 ms |
| [3 · Ambas cachés](prueba_placa_caches/evidencia/matmul_20261127_r1_m3/resultado.json) | 2.421.399 | 24,21 ms |

Para repetir el cálculo, dividí ciclos_mediana_restantes del modo 1 por el valor del modo 3. En esa campaña dio **6,75×**. Es una referencia de rendimiento. La corrección la determina el analizador comparando las salidas.

## Si algo falla

- **No aparece xsdb.** Usá la ruta completa de Linux del paso 1. Si falla source, comprobá pwd y file exists.
- **Cable distinto o destino no único.** El script espera el cable $::env(KR260_JTAG_SERIAL), un PSU y un Cortex-A53 #0. Revisá alimentación, USB, Hardware Manager y otros clientes. En una sesión de diagnóstico usá connect y después targets. Cerrala antes de repetir. No fuerces otro ID ni saltees el control de cable.
- **La evidencia ya existe.** Volvé a generar tag en una sesión nueva. Conservá los resultados anteriores, incluidos los fallos.
- **Hash distinto.** Revisá el paquete y el archivo señalado. No regeneres el hash solo para pasar el control. La verificación depende también del respaldo implementacion_ddr que está junto a la campaña real.
- **FSBL fuera del bucle esperado.** Para este ELF se espera PC 0xFFFC85EC o 0xFFFC85F0 y estado 0 en 0xFFD80060. Ante otro valor, preparación inválida o relectura diferente, guardá la salida y no liberes manualmente el reset.
- **Timeout o error del analizador.** Conservá la carpeta de evidencia y la consola. No cuentes la corrida como PASS. Comprobá el último paso que terminó y reiniciá el procedimiento con etiqueta nueva.

---

# Apéndice histórico · Generación del hardware del 13/11/2026

El texto original que sigue registra cómo se generó el paquete. Los comandos de systemctl pertenecen a la campaña de implementación. No se necesitan para ejecutar las pruebas en XSDB.

# Campaña DDR cacheable a 100 MHz

Salida aislada del 13/11/2026. El servicio `cva6-caches100-20261113.service` tiene un límite de ocho horas desde su arranque; se detiene antes si obtiene un cierre válido y exporta el paquete. No programa la placa y no baja la frecuencia.

La copia procede de las fuentes congeladas de `../implementacion_ddr/source`. Se conserva CAST3, la ROM mínima y el mapa DDR. El único cambio RTL intencional declara cacheable la ventana CVA6 `0x80000000..0xBFFFFFFF`; los registros de habilitación I/D arrancan en uno. El define legado permanece para no alterar otros ajustes del proyecto, pero ya no gobierna la política de caché de esta variante. Ver `cache_change.diff`.

Se comprueba antes y después de los intentos la integridad de las fuentes originales, el paquete validado y la evidencia de placa. `protected_before.json` conserva los hashes iniciales y `protected_verification.json` registra la última comprobación.

Intentos secuenciales: incremental desde el DCP validado, ExploreWithRemap, ExtraTimingOpt, NetDelay_high, síntesis PerfOptimized_high con Remap, RefinePlacement, PerfOptimized_high con ExtraTimingOpt y AreaOptimized_high con Remap. Se reutiliza la síntesis cuando corresponde. Se aplican optimizaciones físicas finales Explore y AggressiveExplore si sigue fallando. Hay controles de memoria, disco, reloj real IOPLL/10 y límite de tiempo. No se relajan las restricciones para obtener un PASS.

## Consultar

```bash
systemctl --user status cva6-caches100-20261113.service --no-pager
cat state.json
cat resultados.json
cat RESUMEN.md
tail -n 40 driver.log
```

## Detener

```bash
systemctl --user stop cva6-caches100-20261113.service
```

Si cierra: `paquete_ddr_100mhz/` tendrá BIT, LTX, XSA, FSBL, DCP, hashes y reportes. El cierre se acepta solamente con reportes post-route válidos, setup/hold/pulso sin violaciones, ruteo completo, controles DRC/restricciones y comprobación del reloj.

El estado `complete` significa cierre STA y exportación, no validación física. El test de memoria adjunto requiere revisar el protocolo de caché y el buzón antes de ejecutarlo en placa; con cachés activas ya no demuestra por sí solo lecturas directas a DDR. `complete_without_closure` conserva los intentos y sus métricas; `needs_review` indica un problema de herramientas o validación.
