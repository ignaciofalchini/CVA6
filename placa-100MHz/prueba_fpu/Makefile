CROSS_COMPILE ?= /home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-

.PHONY: all
all: fpu.bin.sha256

fpu.elf: fpu.S ../prueba_placa_caches/src/link.ld
	$(CROSS_COMPILE)gcc -nostdlib -nostartfiles -static -march=rv64imfd_zicsr_zifencei -mabi=lp64 -mno-relax -Wl,--no-relax,--build-id=none -T ../prueba_placa_caches/src/link.ld $< -o $@

fpu.bin: fpu.elf
	$(CROSS_COMPILE)objcopy -O binary $< $@

fpu.bin.sha256: fpu.bin
	sha256sum $< > $@
