if {![info exists ::env(KR260_JTAG_SERIAL)] || ![regexp {^[a-zA-Z0-9_-]+$} $::env(KR260_JTAG_SERIAL)]} {
  error "Definí KR260_JTAG_SERIAL con el número de serie del cable reservado"
}
# Cargar en una consola Vivado nueva (sin XPR). No programa la FPGA.
namespace eval cacheila {
 variable base [file dirname [file normalize [info script]]]
 proc armar {folder fase} {
  variable base;variable ila;variable destino
  set destino [file normalize $folder]
  if {![file exists [file join $destino session.json]]} {error "Primero cargar la prueba desde xsdb"}
  if {[file exists [file join $destino ila.csv]]} {error "La captura ya existe: conservarla"}
  set labels [dict create arranque _start i_caliente i_warm d_caliente d_warm fin done]
  if {![dict exists $labels $fase]} {error "Fase: arranque, i_caliente, d_caliente o fin"}
  set f [open [file join $base build symbols.txt] r];set syms [read $f];close $f
  set label [dict get $labels $fase]
  set pattern [format {^([0-9a-fA-F]+) [Tt] %s$} $label]
  if {![regexp -line $pattern $syms -> pc]} {error "Símbolo no encontrado: $label"}
  open_hw_manager
  connect_hw_server -allow_non_jtag
  set target [get_hw_targets -quiet *$::env(KR260_JTAG_SERIAL)]
  if {[llength $target]!=1} {error "Cable JTAG esperado no encontrado de forma única"}
  open_hw_target $target
  set dev [get_hw_devices -quiet xck26_0]
  if {[llength $dev]!=1} {error "Se esperaba xck26_0"}
  set pkg [file normalize [file join $base .. paquete_ddr_100mhz]]
  set_property PROBES.FILE [file join $pkg kr260_top.ltx] $dev
  set_property FULL_PROBES.FILE [file join $pkg kr260_top.ltx] $dev
  refresh_hw_device $dev
  set ila [get_hw_ilas -of_objects $dev -filter {CELL_NAME=~"i_kr260_axi_ila"}]
  if {[llength $ila]!=1} {error "ILA no detectado; revisar FSBL, reloj y par BIT/LTX"}
  reset_hw_ila $ila
  set_property CONTROL.TRIGGER_CONDITION AND $ila
  set_property CONTROL.TRIGGER_POSITION 0 $ila
  set_property TRIGGER_COMPARE_VALUE eq1'b1 [get_hw_probes m_debug_commit_valid -of_objects $ila]
  set_property TRIGGER_COMPARE_VALUE "eq64'h$pc" [get_hw_probes m_debug_commit_pc -of_objects $ila]
  # No escribir CONTROL.TRIGGER_MODE: es de solo lectura.
  puts "Revisar que las demás sondas no tengan comparadores activos. PC=$pc fase=$fase"
  foreach p [get_hw_probes -of_objects $ila] {puts "$p [get_property -quiet TRIGGER_COMPARE_VALUE $p]"}
  set f [open [file join $destino trigger.txt] w];puts $f "fase=$fase pc=$pc";close $f
  puts "Cuando los comparadores sean correctos: cacheila::iniciar"
 }
 proc iniciar {} {variable ila;run_hw_ila $ila}
 proc guardar {} {
  variable ila;variable destino
  set status [get_property STATUS.CORE_STATUS $ila]
  if {$status ne "FULL"} {error "Captura no completa: $status"}
  write_hw_ila_data -csv_file [file join $destino ila.csv] [upload_hw_ila_data $ila]
 }
}
puts "Definiciones cargadas; todavía no se conectó Vivado."
