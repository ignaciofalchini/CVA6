# CAST3 con la ROM minima, para ejecutar programas desde la DDR.
# Trabaja en una copia privada y nunca programa la placa.
#   preflight <xpr> <salida> <mhz>
#   intento   <xpr> <salida> <mhz> <etiqueta_sintesis> <estrategia_sintesis>
#             <nombre> <estrategia_impl|clone> <dcp_incremental|->
#   export    <dcp_dir> <paquete> <mhz>
proc periodo {mhz} { return [expr {$mhz == 100 ? 10.0 : 11.0}] }
proc marker {out stage {message ""}} {
    set f [open [file join $out execution.json.partial] w]
    set texto [string map [list \\ \\\\ \" \\\" \n " " \r " " \t " "] $message]
    puts $f "{\"execution\":\"$stage\",\"variant_regs\":3,\"message\":\"$texto\"}"
    close $f
    file rename -force [file join $out execution.json.partial] [file join $out execution.json]
}
proc clone_steps {from to} {
    foreach property [list_property $from STEPS.*] {
        set value [get_property $property $from]
        if {[string match *.TCL.* $property] && $value ne ""} { error "Hook inesperado: $property=$value" }
        if {[catch {set_property $property $value $to} reason]} {
            if {[get_property -quiet $property $to] ne $value} { error "No se pudo copiar $property: $reason" }
        }
    }
}
proc reloj_ok {mhz} {
    set clk [get_clocks -quiet clk_pl_0]
    if {[llength $clk] != 1 || [get_property IS_GENERATED $clk]
        || abs([get_property PERIOD $clk] - [periodo $mhz]) > 0.00051} {
        error "Se esperaba clk_pl_0 a [periodo $mhz] ns; hay: $clk"
    }
}
proc worst {type} {
    return [get_property SLACK [get_timing_paths -delay_type $type -max_paths 1 -nworst 1]]
}
proc complete {run stage} {
    set object [get_runs $run]
    if {[llength $object] != 1} { error "Se esperaba un run: $run" }
    set status [get_property STATUS $object]
    set directory [get_property DIRECTORY $object]
    if {$directory eq "" || ![file isdirectory $directory]} { error "$run sin carpeta; estado: $status" }
    if {[regexp -nocase {(^|[[:space:]])(error|failed|cancelled|canceled|aborted|running)([[:space:]!:]|$)} $status]
        || [string match -nocase "Not started $stage*" $status]} {
        error "$run no termino $stage; estado: $status"
    }
    if {[llength [glob -nocomplain -types f -directory $directory .*error.rst]]
        || [file exists [file join $directory .stop.rst]]
        || [file exists [file join $directory __synthesis_is_running__]]} {
        error "$run tiene marcas de fallo o sigue corriendo; estado: $status"
    }
    set filename [expr {$stage eq "route_design" ? "kr260_top_routed.dcp" : "kr260_top.dcp"}]
    set checkpoint [file join $directory $filename]
    if {![file isfile $checkpoint] || [file size $checkpoint] <= 0} {
        error "$run sin checkpoint de $stage; estado: $status"
    }
    puts "DDR_ETAPA_COMPLETA run=$run stage=$stage checkpoint=$checkpoint status=$status"
    return $checkpoint
}
proc fuentes_ok {root} {
    set f [open [file join $root core include ariane_pkg.sv] r]
    set data [read $f]; close $f
    if {![regexp {LAT_CONV\s*=\s*'d3\s*;} $data]} { error "Se esperaba LAT_CONV=3" }
    set rom [get_files -quiet */corev_apu/bootrom/bootrom.sv]
    if {[llength $rom] != 1} { error "Se esperaba la ROM minima en el proyecto: $rom" }
    if {[llength [get_files -quiet *bootrom_kr260_memory_test.sv]]} { error "La ROM de test sigue en el proyecto" }
    set defs [get_property VERILOG_DEFINE [get_filesets sources_1]]
    if {[lsearch -exact $defs KR260_MEMORY_TEST_BOOTROM] < 0} { error "Falta el define legado conservado; la politica de caches se verifica en RTL" }
    set cf [open [file join $root corev_apu fpga src ariane_kr260.sv] r]
    set cache_rtl [read $cf]; close $cf
    if {![string match *KR260_CACHES_ENABLED_VARIANT* $cache_rtl]
        || ![regexp {cfg.NrCachedRegionRules = unsigned'\(1\);} $cache_rtl]
        || [regexp {cfg.NrCachedRegionRules = unsigned'\(0\);} $cache_rtl]} {
        error "La variante no tiene DDR cacheable"
    }
    if {[get_property TOP [get_filesets sources_1]] ne "kr260_top"} { error "El top debe ser kr260_top" }
}
proc ps_xdc_ok {mhz} {
    set files [get_files -all -quiet *zynq_ultra_ps_e_0_0.xdc]
    if {[llength $files] != 1} { error "Se esperaba un XDC del PS: $files" }
    set f [open [lindex $files 0] r]; set data [read $f]; close $f
    if {![regexp {create_clock\s+-name\s+clk_pl_0\s+-period\s+"?([0-9.]+)"?} $data -> value]
        || abs($value - [periodo $mhz]) > 0.0005} {
        error "El XDC del PS no define clk_pl_0 a [periodo $mhz] ns"
    }
    puts "DDR_PS_XDC clk_pl_0 period=$value"
}
proc preflight {project out mhz} {
    set root [file normalize [file join [file dirname $project] .. .. ..]]
    file mkdir $out
    set_param general.maxThreads 2
    open_project $project
    fuentes_ok $root
    set bd [get_files kr260_ps_ddr_bd.bd]
    if {[llength $bd] != 1} { error "Se esperaba un BD: $bd" }
    open_bd_design $bd
    set ps [get_bd_cells zynq_ultra_ps_e_0]
    set before [get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__ACT_FREQMHZ $ps]
    set_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ [expr {$mhz == 100 ? 100 : 90.909}] $ps
    validate_bd_design
    set actual [get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__ACT_FREQMHZ $ps]
    set source [get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__SRCSEL $ps]
    set div0 [get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__DIVISOR0 $ps]
    set div1 [get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__DIVISOR1 $ps]
    puts "DDR_PL0 before=$before actual=$actual source=$source div0=$div0 div1=$div1"
    set want [expr {$mhz == 100 ? 10 : 11}]
    if {$source ne "IOPLL" || $div0 != $want || $div1 != 1 || abs($actual - 999.99 / $want) > 0.01} {
        error "PL0 no es IOPLL/$want: actual=$actual div0=$div0 div1=$div1"
    }
    save_bd_design
    # El .gen copiado del repositorio puede venir de otra frecuencia.
    reset_target all $bd
    generate_target all $bd
    catch { config_ip_cache -export [get_ips -all kr260_ps_ddr_bd_zynq_ultra_ps_e_0_0] }
    export_ip_user_files -of_objects $bd -no_script -sync -force -quiet
    create_ip_run $bd
    foreach f [make_wrapper -files $bd -top -language Verilog] {
        if {[llength [get_files -quiet $f]] == 0} { add_files -norecurse $f }
    }
    close_bd_design [current_bd_design]
    foreach ip [get_ips -exclude_bd_ips] { generate_target all $ip }
    ps_xdc_ok $mhz
    # El top sintetiza el PS como caja negra: el reloj de sintesis va aparte.
    set sx [file join $out synth_${mhz}mhz.xdc]
    set f [open $sx w]
    set p [periodo $mhz]
    puts $f "create_clock -name clk_pl_0 -period [format %.3f $p] -waveform {0 [expr {$p / 2}]} \[get_pins {i_ps_ddr/kr260_ps_ddr_bd_i/zynq_ultra_ps_e_0/pl_clk0}\]"
    close $f
    set cset ddr_c$mhz
    if {![llength [get_filesets -quiet $cset]]} { create_fileset -constrset $cset }
    add_files -fileset $cset -norecurse [file join $root corev_apu fpga constraints kr260.xdc] $sx
    set_property PROCESSING_ORDER LATE [get_files $sx]
    set_property USED_IN_SYNTHESIS true [get_files $sx]
    set_property USED_IN_IMPLEMENTATION false [get_files $sx]
    foreach run [get_runs -quiet *zynq_ultra_ps_e_0_0_synth_1] { catch { reset_run $run } }
    update_compile_order -fileset sources_1
    report_ip_status -file [file join $out ip_status.rpt]
    set f [open [file join $out pl0_config.json] w]
    puts $f "{\"before_mhz\":$before,\"actual_mhz\":$actual,\"source\":\"$source\",\"divisor0\":$div0,\"divisor1\":$div1}"
    close $f
    close_project
}
proc hook {path lines} {
    if {![file exists $path]} {
        set f [open $path w]
        foreach line $lines { puts $f $line }
        close $f
    }
    return $path
}
proc sin_reportes {run} {
    foreach property [list_property [get_runs $run] STEPS.*.REPORTS] { set_property $property {} [get_runs $run] }
    set_property AUTO_INCREMENTAL_CHECKPOINT 0 [get_runs $run]
    set_property INCREMENTAL_CHECKPOINT {} [get_runs $run]
}
proc intento {project out mhz synth_tag synth_strategy name impl_strategy incremental} {
    set root [file normalize [file join [file dirname $project] .. .. ..]]
    set hooks [file normalize [file join $out .. .. hooks]]
    file mkdir $out $hooks
    set period [periodo $mhz]
    marker $out synthesis_running
    set_param general.maxThreads 2
    open_project $project
    fuentes_ok $root
    ps_xdc_ok $mhz
    set cset ddr_c$mhz
    set sr s${mhz}_$synth_tag
    set ir i_$name
    set sx [lindex [get_files -of_objects [get_filesets $cset] synth_${mhz}mhz.xdc] 0]
    if {![llength [get_runs -quiet $sr]]} {
        create_run $sr -srcset sources_1 -constrset $cset -flow [get_property FLOW [get_runs synth_1]] -strategy $synth_strategy
        if {$synth_strategy eq [get_property STRATEGY [get_runs synth_1]]} { clone_steps [get_runs synth_1] [get_runs $sr] }
        sin_reportes $sr
        set_property STEPS.SYNTH_DESIGN.ARGS.INCREMENTAL_MODE off [get_runs $sr]
        set_property STEPS.SYNTH_DESIGN.TCL.PRE [hook [file join $hooks synth_threads.tcl] {{set_param general.maxThreads 2}}] [get_runs $sr]
        set_property STEPS.SYNTH_DESIGN.TCL.POST [hook [file join $hooks verify_clock_$mhz.tcl] [list [list read_xdc $sx] {set clk [get_clocks -quiet clk_pl_0]} "if {\[llength \$clk\] != 1 || abs(\[get_property PERIOD \$clk\] - $period) > 0.00001} { error {Reloj de sintesis incorrecto} }"]] [get_runs $sr]
    }
    if {[get_property PROGRESS [get_runs $sr]] ne "100%"} {
        launch_runs $sr -jobs 1
        wait_on_run $sr
    }
    complete $sr synth_design
    marker $out implementation_running
    if {[llength [get_runs -quiet $ir]]} { error "El intento ya existe: $ir" }
    set clone [expr {$impl_strategy eq "clone"}]
    set strategy [expr {$clone ? [get_property STRATEGY [get_runs impl_1]] : $impl_strategy}]
    create_run $ir -parent_run $sr -constrset $cset -flow [get_property FLOW [get_runs impl_1]] -strategy $strategy
    if {$clone} {
        clone_steps [get_runs impl_1] [get_runs $ir]
    } else {
        catch { set_property {STEPS.ROUTE_DESIGN.ARGS.MORE OPTIONS} -tns_cleanup [get_runs $ir] }
    }
    sin_reportes $ir
    set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED 1 [get_runs $ir]
    set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.ARGS.DIRECTIVE Explore [get_runs $ir]
    if {$incremental ne "-"} {
        set_property INCREMENTAL_CHECKPOINT $incremental [get_runs $ir]
        if {[catch {set_property INCREMENTAL_CHECKPOINT.DIRECTIVE TimingClosure [get_runs $ir]} reason]} {
            puts "DDR_AVISO directiva incremental no aplicada: $reason"
        }
    }
    set_property STEPS.INIT_DESIGN.TCL.PRE [hook [file join $hooks impl_threads.tcl] {{set_param general.maxThreads 4}}] [get_runs $ir]
    set f [open [file join $out run_settings.txt] w]
    foreach run [list $sr $ir] {
        puts $f "$run strategy=[get_property STRATEGY [get_runs $run]] incremental=[get_property INCREMENTAL_CHECKPOINT [get_runs $run]]"
        foreach p [list_property [get_runs $run] STEPS.*] { puts $f "$p = [get_property $p [get_runs $run]]" }
    }
    close $f
    set_param general.maxThreads 4
    launch_runs $ir -to_step route_design -jobs 1
    wait_on_run $ir
    set routed [complete $ir route_design]
    close_project
    marker $out finalizing
    open_checkpoint $routed
    reloj_ok $mhz
    puts "DDR_RUTEADO WNS=[worst max] WHS=[worst min]"
    phys_opt_design -directive Explore
    reloj_ok $mhz
    set extra false
    if {[worst max] < 0 || [worst min] < 0} {
        set extra true
        phys_opt_design -directive AggressiveExplore
        reloj_ok $mhz
    }
    set boxes [get_cells -quiet -hier -filter {IS_BLACKBOX == 1}]
    if {[llength $boxes]} { error "Cajas negras despues de rutear: $boxes" }
    report_clocks -file [file join $out clocks.rpt]
    report_methodology -file [file join $out methodology.rpt]
    report_timing_summary -delay_type min_max -report_unconstrained -check_timing_verbose -max_paths 30 -input_pins -file [file join $out timing_summary.rpt]
    check_timing -verbose -file [file join $out check_timing.rpt]
    report_route_status -file [file join $out route_status.rpt]
    report_drc -file [file join $out drc.rpt]
    report_bus_skew -file [file join $out bus_skew.rpt]
    report_utilization -file [file join $out utilization.rpt]
    report_timing -delay_type max -max_paths 100 -nworst 1 -input_pins -file [file join $out critical_setup.rpt]
    write_checkpoint -force [file join $out final.dcp]
    set f [open [file join $out execution.json.partial] w]
    puts $f "{\"execution\":\"complete\",\"period_ns\":$period,\"observed_period_ns\":[get_property PERIOD [get_clocks clk_pl_0]],\"variant_regs\":3,\"aggressive_explore\":$extra,\"finished_epoch\":[clock seconds]}"
    close $f
    file rename -force [file join $out execution.json.partial] [file join $out execution.json]
    close_design
}
proc exportar {folder package mhz} {
    file mkdir $package
    set_param general.maxThreads 4
    open_checkpoint [file join $folder final.dcp]
    reloj_ok $mhz
    set wns [worst max]
    set whs [worst min]
    puts "DDR_EXPORT period=[get_property PERIOD [get_clocks clk_pl_0]] WNS=$wns WHS=$whs"
    if {$wns < 0 || $whs < 0} { error "final.dcp no cumple timing: WNS=$wns WHS=$whs" }
    write_bitstream -force [file join $package kr260_top.bit]
    write_debug_probes -force [file join $package kr260_top.ltx]
    write_hw_platform -fixed -include_bit -force -file [file join $package kr260_cva6_${mhz}mhz.xsa]
    close_design
}
if {[info exists ::ddr_library_only] && $::ddr_library_only} { return }
set mode [lindex $argv 0]
set rest [lrange $argv 1 end]
if {[catch {
    switch -- $mode {
        preflight { preflight {*}$rest }
        intento   { intento {*}$rest }
        export    { exportar {*}$rest }
        default   { error "Modo desconocido: $mode" }
    }
} reason options]} {
    puts stderr "DDR_ERROR: $reason"
    puts stderr [dict get $options -errorinfo]
    if {$mode eq "intento"} { catch { marker [lindex $rest 1] error $reason } }
    catch { close_project }
    exit 2
}
exit 0
