OUTPUT_ARCH(riscv)
ENTRY(_start)
SECTIONS {
 . = 0x80000000;
 .text : { *(.text.init) *(.text*) }
 .rodata : { *(.rodata*) }
 .data : { *(.data*) }
 .bss : { *(.bss*) *(COMMON) }
 /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) }
 ASSERT(_start == 0x80000000, "Entry distinto al salto fijo de la ROM")
 ASSERT(. < 0x80100000, "La imagen invade la zona de datos")
}
