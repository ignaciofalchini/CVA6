# Genera las fuentes del FSBL desde un XSA. Nunca se conecta a la placa.
if {$argc != 2} {puts stderr {Uso: generar_fsbl_100.tcl XSA SALIDA_NUEVA}; exit 2}
lassign $argv xsa output
if {![file isfile $xsa]} {puts stderr {Falta el XSA}; exit 2}
if {[file exists $output]} {puts stderr {La salida ya existe}; exit 2}
if {[catch {
    hsi::open_hw_design $xsa
    hsi::generate_app -app zynqmp_fsbl -proc psu_cortexa53_0 -os standalone -dir $output
    hsi::close_hw_design [hsi::current_hw_design]
} message options]} {
    puts stderr "FSBL100_HSI_ERROR: $message"
    if {[dict exists $options -errorinfo]} {puts stderr [dict get $options -errorinfo]}
    exit 1
}
puts FSBL100_GENERACION_COMPLETA_SIN_PLACA
exit 0
