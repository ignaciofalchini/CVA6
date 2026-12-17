namespace eval ddr1g {
    variable base [file dirname [file normalize [info script]]]

    proc muestrear {folder} {
        set file [open [file join $folder muestras_ps.txt] {WRONLY CREAT EXCL}]
        try {
            for {set start 0x80001000} {$start < 0xbfffe000} {set start $end} {
                set end [expr {min(($start & ~0xfffff) + 0x100000, 0xbfffe000)}]
                foreach addr [list $start [expr {$end - 8}]] {
                    set ps [format 0x%X [expr {$addr + 0x780000000}]]
                    set words [mrd -value $ps 2]
                    if {[llength $words] != 2} {error "Lectura incompleta en $ps"}
                    lassign $words low high
                    puts $file [format {%08X %08X %08X} $addr \
                        [expr {$low & 0xffffffff}] [expr {$high & 0xffffffff}]]
                }
            }
        } finally {
            close $file
        }
    }

    proc probar {tag} {
        variable base
        set image [file join $base barrido.bin]
        set digest [lindex [exec sha256sum -- $image] 0]
        if {$digest ne [lindex [icache4::leer_binario $image.sha256] 0]} {
            error "Hash incorrecto de barrido.bin"
        }
        set bytes [file size $image]
        if {$bytes == 0 || $bytes > 4096 || ($bytes % 4) != 0} {
            error "El binario debe caber en los 4 KiB reservados y tener tamaño múltiplo de 4"
        }

        cacheprobe::preparar 1 ddr1g_$tag
        set folder $::cacheprobe::folder
        cacheprobe::select_one {Cortex-A53 #0}
        set pc 0x[dict get [rrd -nvlist pc] pc]
        set fsbl [cacheprobe::rd 0xffd80060]
        puts [format {FSBL PC=0x%X estado=0x%08X} $pc $fsbl]
        if {($pc != 0xfffc85ec && $pc != 0xfffc85f0) || $fsbl != 0} {
            error "Falló la preparación del FSBL. Se mantiene el CVA6 en reset."
        }
        rst -processor
        after 1500
        cacheprobe::check_ready

        set nonce [clock microseconds]
        mwr 0x83ffff000 0 32
        mwr 0x83fffe008 [expr {$nonce & 0xffffffff}]
        mwr 0x83fffe00c [expr {$nonce >> 32}]
        dow -data $image 0x800000000
        set copy [file join $folder programa_releido.bin]
        mrd -bin -file $copy 0x800000000 [expr {$bytes / 4}]
        if {[icache4::leer_binario $copy] ne [icache4::leer_binario $image]} {
            error "El programa releído desde DDR difiere. Se mantiene el CVA6 en reset."
        }
        set session [open [file join $folder sesion.json] {WRONLY CREAT EXCL}]
        puts $session [format {{"nonce":%d,"sha256":"%s"}} $nonce $digest]
        close $session

        cacheprobe::check_ready
        mwr 0xff0a002c 0x7fff8000
        if {([cacheprobe::rd 0xff0a0054] & 0x80000000) == 0} {
            error "El GPIO de reset del CVA6 no confirmó la liberación"
        }
        set start [clock milliseconds]
        set deadline [expr {$start + 600000}]
        set status [cacheprobe::rd 0x83ffff010]
        while {$status == 0 && [clock milliseconds] < $deadline} {
            set progress [cacheprobe::rd 0x83ffff018]
            puts [format {PROGRESO %ds fase=%d bloques=%d/1024 errores=%u} \
                [expr {([clock milliseconds] - $start) / 1000}] [expr {$progress >> 16}] \
                [expr {$progress & 0xffff}] [cacheprobe::rd 0x83ffff020]]
            flush stdout
            after 5000
            set status [cacheprobe::rd 0x83ffff010]
        }

        mrd -bin -file [file join $folder mailbox.bin] 0x83ffff000 32
        if {$status == 1} {
            puts "Barrido terminado. Muestreando los extremos de cada bloque desde el PS."
            flush stdout
            if {[catch {muestrear $folder} message]} {
                puts "ERROR_MUESTREO_PS=$message"
            }
        }
        puts "Evidencia: $folder"
        puts [exec python3 -B [file join $base analizar.py] $folder]
    }
}

source [file join $::ddr1g::base .. prueba_icache_4vias jtag.tcl]
