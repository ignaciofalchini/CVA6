# Prueba de flujo Tcl con APIs simuladas; NO valida la API real de Vivado.
set base [file dirname [file normalize [info script]]]
source [file join $base board.tcl]
source [file join $base ila.tcl]
proc open_hw_manager {} {}
proc connect_hw_server {args} {}
proc get_hw_targets {args} {return cable}
proc open_hw_target {args} {}
proc get_hw_devices {args} {return xck26_0}
proc set_property {args} {}
proc refresh_hw_device {args} {}
proc get_hw_ilas {args} {return ila}
proc reset_hw_ila {args} {}
proc get_hw_probes {args} {return probe}
proc get_property {args} {return X}
set tmp [file join /tmp cache-probe-tcl-[pid]]
file mkdir $tmp
set f [open [file join $tmp session.json] w];puts $f {{}};close $f
try {
 foreach fase {arranque i_caliente d_caliente fin} {cacheila::armar $tmp $fase}
 if {![catch {cacheprobe::ejecutar}]} {error "Permitió ejecutar sin cargar"}
 if {![catch {cacheprobe::cargar 0}]} {error "Permitió cargar sin preparar"}
 puts "PASS: flujo Tcl simulado, símbolos y guardas. Sin acceso a hardware."
} finally {file delete -force $tmp}
