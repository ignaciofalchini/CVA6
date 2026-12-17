# Cargar este archivo solo define procedimientos.
namespace eval icache4 {
    variable base [file dirname [file normalize [info script]]]

    proc leer_binario {path} {
        set file [open $path rb]
        try {
            return [read $file]
        } finally {
            close $file
        }
    }

    proc informar {folder nonce mode} {
        set raw [leer_binario [file join $folder mailbox.bin]]
        if {[string length $raw] != 104} {
            error "INCOMPLETO: tamaño inesperado del buzón"
        }
        binary scan $raw w* fields
        lassign $fields magic got_nonce got_mode status phase location expected actual csr cold warm sweeps cycles

        set report [list [format {estado=%d fase=%d nonce=%d modo=%d} $status $phase $got_nonce $got_mode]]
        if {$status == -2} {
            lappend report [format {TRAP: mepc=0x%X mcause=0x%X mtval=0x%X} $location $expected $actual]
        } elseif {$status == -1} {
            lappend report [format {dirección o CSR=0x%X esperado=0x%X leído=0x%X vueltas=%d} $location $expected $actual $sweeps]
        }
        if {$status == 0} {
            set verdict "INCOMPLETO: el CVA6 no publicó un resultado"
        } elseif {$magic != 0x4943414348453034 || $got_nonce != $nonce || $got_mode != $mode} {
            set verdict "INCOMPLETO: identidad del buzón pendiente"
        } elseif {$status == -1 || $status == -2} {
            set verdict "FALLO_FUNCIONAL"
        } elseif {$status != 1 || $phase != 4 || $sweeps != 1024} {
            set verdict "INCOMPLETO"
        } elseif {$csr != $mode || $cycles <= 0} {
            set verdict "INCONCLUSO: instrumentación inválida"
        } elseif {$mode == 0} {
            if {$cold == 0 && $warm == 0} {
                set verdict "CONTROL_SIN_ICACHE_OK"
            } else {
                set verdict "INCONCLUSO: hubo misses contados con la I-cache apagada"
            }
        } elseif {$cold < 256 || $warm < 0 || $warm > 32} {
            set verdict "INCONCLUSO: firmas correctas, misses fuera del criterio"
        } else {
            set verdict "PASS_ICACHE_4VIAS"
        }

        lappend report [format {CSR I=%d | misses frío=%d | misses caliente=%d | vueltas calientes=%d | ciclos calientes=%d} $csr $cold $warm $sweeps $cycles]
        set message [join [linsert $report 0 $verdict] "\n"]
        set file [open [file join $folder resultado.txt] {WRONLY CREAT EXCL}]
        try {
            puts $file $message
        } finally {
            close $file
        }
        puts $message
        puts "Evidencia: $folder"
        if {$verdict ni {"PASS_ICACHE_4VIAS" "CONTROL_SIN_ICACHE_OK"}} {
            error $verdict
        }
        return $verdict
    }

    proc probar {tag {modo 1}} {
        variable base
        if {$modo ni {0 1}} {
            error "Modo 1 para probar la I-cache, modo 0 para el control"
        }
        if {![regexp {^[A-Za-z0-9_-]+$} $tag]} {
            error "Elegir una etiqueta nueva con letras, números, guion o subrayado"
        }
        set image [file join $base icache4.bin]
        set hash_file [file join $base icache4.bin.sha256]
        set digest [lindex [exec sha256sum -- $image] 0]
        if {$digest ne [lindex [leer_binario $hash_file] 0]} {
            error "El SHA-256 del binario difiere del publicado"
        }
        set bytes [file size $image]
        if {$bytes != 0x4c00} {
            error "Tamaño inesperado del binario"
        }

        # Reusar el arranque conocido y la verificación de los paquetes.
        cacheprobe::preparar $modo icache4_$tag
        set folder $::cacheprobe::folder
        cacheprobe::select_one {Cortex-A53 #0}
        set raw_pc [dict get [rrd -nvlist pc] pc]
        if {![regexp -nocase {^(?:0x)?([0-9a-f]+)$} $raw_pc -> pc_hex]} {
            error "Formato inesperado en el PC del A53: $raw_pc"
        }
        set pc 0x$pc_hex
        set fsbl_status [cacheprobe::rd 0xffd80060]
        set message [format {FSBL PC=0x%X estado=0x%08X} $pc $fsbl_status]
        set file [open [file join $folder fsbl.txt] {WRONLY CREAT EXCL}]
        try {
            puts $file $message
        } finally {
            close $file
        }
        puts $message
        if {($pc != 0xfffc85ec && $pc != 0xfffc85f0) || $fsbl_status != 0} {
            error "Falló la verificación del FSBL. Se mantiene el CVA6 en reset."
        }
        rst -processor
        after 1500
        cacheprobe::check_ready

        set nonce [clock microseconds]
        mwr 0x83ffff000 0 26
        mwr 0x83fffe000 $modo
        mwr 0x83fffe004 0
        mwr 0x83fffe008 [expr {$nonce & 0xffffffff}]
        mwr 0x83fffe00c [expr {$nonce >> 32}]
        dow -data $image 0x800000000
        set copy [file join $folder programa_releido.bin]
        mrd -bin -file $copy 0x800000000 [expr {$bytes / 4}]
        if {[leer_binario $copy] ne [leer_binario $image]} {
            error "La imagen releída desde DDR difiere. Se mantiene el CVA6 en reset."
        }
        set file [open [file join $folder sesion.txt] {WRONLY CREAT EXCL}]
        try {
            puts $file "nonce=$nonce modo=$modo sha256=$digest"
        } finally {
            close $file
        }

        cacheprobe::check_ready
        mwr 0xff0a002c 0x7fff8000
        if {([cacheprobe::rd 0xff0a0054] & 0x80000000) == 0} {
            error "El GPIO de reset del CVA6 no confirmó la liberación"
        }
        set deadline [expr {[clock milliseconds] + 30000}]
        while {[cacheprobe::rd 0x83ffff018] == 0 && [clock milliseconds] < $deadline} {
            after 250
        }
        mrd -bin -file [file join $folder mailbox.bin] 0x83ffff000 26
        return [informar $folder $nonce $modo]
    }
}

source [file join $::icache4::base .. prueba_placa_caches board.tcl]
puts "Usar icache4::probar ETIQUETA 1 para completar la corrida."
