namespace eval matbench {
    variable base [file dirname [file normalize [info script]]]

    proc probar {tag modo} {
        variable base
        if {$modo ni {1 3}} {error "Modo 1 sin D-cache o modo 3 con D-cache"}
        set image [file join $base matmul.bin]
        set digest [lindex [exec sha256sum -- $image] 0]
        if {$digest ne [lindex [icache4::leer_binario $image.sha256] 0]} {
            error "Hash incorrecto de matmul.bin"
        }
        set bytes [file size $image]
        if {$bytes == 0 || ($bytes % 4) != 0} {error "Tamaño inesperado de matmul.bin"}

        cacheprobe::preparar $modo matmul_$tag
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
        mwr 0x83ffff000 0 48
        mwr 0x83fffe000 $modo
        mwr 0x83fffe004 0
        mwr 0x83fffe008 [expr {$nonce & 0xffffffff}]
        mwr 0x83fffe00c [expr {$nonce >> 32}]
        dow -data $image 0x800000000
        set copy [file join $folder programa_releido.bin]
        mrd -bin -file $copy 0x800000000 [expr {$bytes / 4}]
        if {[icache4::leer_binario $copy] ne [icache4::leer_binario $image]} {
            error "El programa y sus matrices releídas desde DDR difieren. Se mantiene el CVA6 en reset."
        }
        set session [open [file join $folder sesion.json] {WRONLY CREAT EXCL}]
        puts $session [format {{"nonce":%d,"modo":%d,"sha256":"%s"}} $nonce $modo $digest]
        close $session

        cacheprobe::check_ready
        mwr 0xff0a002c 0x7fff8000
        if {([cacheprobe::rd 0xff0a0054] & 0x80000000) == 0} {
            error "El GPIO de reset del CVA6 no confirmó la liberación"
        }
        set deadline [expr {[clock milliseconds] + 30000}]
        set status [cacheprobe::rd 0x83ffff018]
        while {$status == 0 && [clock milliseconds] < $deadline} {
            after 250
            set status [cacheprobe::rd 0x83ffff018]
        }
        mrd -bin -file [file join $folder mailbox.bin] 0x83ffff000 48
        if {$status == 1} {
            mrd -bin -file [file join $folder resultados_fp32.bin] 0x800100000 24576
        }
        puts "Evidencia: $folder"
        puts [exec python3 -B [file join $base analizar.py] $folder]
    }
}

source [file join $::matbench::base .. prueba_icache_4vias jtag.tcl]
