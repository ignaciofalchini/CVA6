CROSS_COMPILE ?= /home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-

.PHONY: all
all: icache4.bin.sha256

icache4.elf: icache4.S link.ld
	$(CROSS_COMPILE)gcc -nostdlib -nostartfiles -static -march=rv64im_zicsr_zifencei -mabi=lp64 -mno-relax -Wl,--no-relax,--build-id=none,--orphan-handling=error -T link.ld $< -o $@

icache4.bin: icache4.elf
	$(CROSS_COMPILE)objcopy -O binary $< $@

icache4.bin.sha256: icache4.bin
	sha256sum $< > $@
