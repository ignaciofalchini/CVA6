CROSS_COMPILE ?= /home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-

.PHONY: all
all: matmul.bin.sha256

entradas.bin: matrices.py
	python3 -B $<

matmul.elf: matmul.S entradas.bin ../prueba_placa_caches/src/link.ld
	$(CROSS_COMPILE)gcc -nostdlib -nostartfiles -static -march=rv64imf_zicsr_zifencei -mabi=lp64 -mno-relax -Wl,--no-relax,--build-id=none -T ../prueba_placa_caches/src/link.ld $< -o $@

matmul.bin: matmul.elf
	$(CROSS_COMPILE)objcopy -O binary $< $@

matmul.bin.sha256: matmul.bin
	sha256sum $< > $@
