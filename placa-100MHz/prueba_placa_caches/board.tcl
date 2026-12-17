if {![info exists ::env(KR260_JTAG_SERIAL)] || ![regexp {^[a-zA-Z0-9_-]+$} $::env(KR260_JTAG_SERIAL)]} {
  error "Definí KR260_JTAG_SERIAL con el número de serie del cable reservado"
}
# source solo define procedimientos. No conecta ni programa hasta llamar preparar.
namespace eval cacheprobe {
 variable base [file dirname [file normalize [info script]]]
 variable stage idle
 variable expected_serial $::env(KR260_JTAG_SERIAL)
 variable selected_serial {}
 proc select_one {name} {
  variable expected_serial; variable selected_serial
  set matches [targets -target-properties -filter [format {name == "%s"} $name]]
  if {[llength $matches]!=1} {error "Se esperaba un target único $name"}
  set props [lindex $matches 0]
  if {![dict exists $props jtag_cable_serial] || [dict get $props jtag_cable_serial] ne $expected_serial} {error "Cable distinto de $expected_serial"}
  set selected_serial [dict get $props jtag_cable_serial]
  targets [dict get $props target_id]
 }
 proc rd {addr} {return [expr {[lindex [mrd -value $addr 1] 0]&0xffffffff}]}
 proc check_ready {} {
  foreach {address mask expected} {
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
   set actual [rd $address]
   puts [format {REG 0x%X = 0x%08X} $address $actual]
   if {($actual&$mask)!=$expected} {error [format {Preparación inválida en 0x%X; no liberar reset} $address]}
  }
 }
 proc preparar {mode tag} {
  variable base;variable stage;variable folder;variable selected_mode
  if {![string is integer -strict $mode] || $mode<0 || $mode>3} {error "Modo 0..3"}
  if {![regexp {^[A-Za-z0-9_-]+$} $tag]} {error "Etiqueta solo letras, números, guion y subrayado"}
  set stage idle
  puts [exec python3 [file join $base verificar_archivos.py]]
  set folder [file join $base evidencia $tag]
  if {[file exists $folder]} {error "La evidencia ya existe: usar etiqueta nueva"}
  file mkdir $folder
  set selected_mode $mode
  connect
  after 4000
  select_one PSU
  mwr 0xffca0010 0
  mwr 0xff5e0200 0x0100
  rst -system
  after 4000
  set package [file normalize [file join $base .. paquete_ddr_100mhz]]
  fpga -f [file join $package kr260_top.bit]
  after 3000
  select_one {Cortex-A53 #0}
  rst -processor
  after 1500
  dow -force [file join $package kr260_fsbl_100mhz_patched.elf]
  con
  after 15000
  stop
  set stage fsbl_stopped
  puts "EJECUTAR rrd pc Y GUARDAR SALIDA. Debe estar en 0xFFFC85EC o 0xFFFC85F0 (XFsbl_Loop de ESTE ELF)."
  puts "Si coincide: cacheprobe::cargar <PC_LEIDO>. Si no: detener, guardar fallo y reiniciar procedimiento completo."
 }
 proc cargar {pc_leido} {
  variable base;variable stage;variable folder;variable selected_mode;variable nonce
  if {$stage ne "fsbl_stopped"} {error "Primero preparar"}
  if {$pc_leido!=0xfffc85ec && $pc_leido!=0xfffc85f0} {error "FSBL no terminó en su bucle normal"}
  # PC confirmado por operador; no se finge una lectura automática.
  rst -processor
  after 1500
  check_ready
  set program [file join $base build cache_probe.bin]
  mwr 0x83ffff000 0 128
  set nonce [clock microseconds]
  mwr 0x83fffe000 $selected_mode
  mwr 0x83fffe004 0
  mwr 0x83fffe008 [expr {$nonce&0xffffffff}]
  mwr 0x83fffe00c [expr {($nonce>>32)&0xffffffff}]
  dow -data $program 0x800000000
  set bytes [file size $program]
  mrd -bin -file [file join $folder programa_releido.bin] 0x800000000 [expr {($bytes+3)/4}]
  set f [open $program rb];set expected [read $f];close $f
  set f [open [file join $folder programa_releido.bin] rb];set actual [read $f];close $f
  if {[string range $actual 0 [expr {$bytes-1}]] ne $expected} {error "Programa distinto en DDR: no liberar reset"}
  set f [open [file join $folder session.json] {WRONLY CREAT EXCL}]
  puts $f [format {{"mode":%d,"nonce":%d,"pc_fsbl_confirmado_manualmente":"0x%X","hardware_result":"PENDING"}} $selected_mode $nonce $pc_leido]
  close $f
  set stage loaded
  puts "Programa verificado y CVA6 en reset. Armar ILA en Vivado; luego cacheprobe::ejecutar"
  puts "CARPETA_EVIDENCIA=$folder"
 }
 proc ejecutar {} {
  variable base;variable stage;variable folder
  if {$stage ne "loaded"} {error "Primero cargar y verificar; para otra corrida usar reset completo"}
  select_one {Cortex-A53 #0}
  check_ready
  set stage released
  mwr 0xff0a002c 0x7fff8000
  set deadline [expr {[clock milliseconds]+30000}]
  set status 0
  while {$status==0 && [clock milliseconds]<$deadline} {
   after 250
   set status [rd 0x83ffff018]
  }
  mrd 0x83ffff000 24
  mrd -bin -file [file join $folder mailbox.bin] 0x83ffff000 128
  if {$status==1} {
   # Tras PASS el código está en su bucle final y D-cache deshabilitada.
   mrd -bin -file [file join $folder datos_finales.bin] 0x800100000 16384
  }
  set stage finished
  puts "Buzón guardado. Guardar también el ILA y la terminal."
  puts [exec python3 [file join $base analizar.py] $folder]
 }
}
puts "Definiciones cargadas; no se accedió a la placa. Ver PROCEDIMIENTO.md."
