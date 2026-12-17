OUTPUT_ARCH(riscv)
ENTRY(_start)
SECTIONS
{
    .text   0x80000000 : { *(.text.start) }
    .probe0 0x80001800 : { KEEP(*(.probe0)) }
    .probe1 0x80002800 : { KEEP(*(.probe1)) }
    .probe2 0x80003800 : { KEEP(*(.probe2)) }
    .probe3 0x80004800 : { KEEP(*(.probe3)) }
    /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) }

    ASSERT(_start == 0x80000000, "La entrada debe coincidir con el salto de la ROM")
    ASSERT(SIZEOF(.text) <= 0x800, "El controlador se superpone con los indices de prueba")
    ASSERT(SIZEOF(.probe0) == 0x400, "La pagina 0 debe tener 64 lineas de 16 bytes")
    ASSERT(SIZEOF(.probe1) == 0x400, "La pagina 1 debe tener 64 lineas de 16 bytes")
    ASSERT(SIZEOF(.probe2) == 0x400, "La pagina 2 debe tener 64 lineas de 16 bytes")
    ASSERT(SIZEOF(.probe3) == 0x400, "La pagina 3 debe tener 64 lineas de 16 bytes")
}
