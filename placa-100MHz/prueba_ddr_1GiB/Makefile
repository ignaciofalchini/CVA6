CROSS_COMPILE ?= /home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-

.PHONY: all
all: barrido.bin.sha256

barrido.elf: barrido.S ../prueba_placa_caches/src/link.ld
	$(CROSS_COMPILE)gcc -nostdlib -nostartfiles -static -march=rv64im_zicsr_zifencei -mabi=lp64 -mno-relax -Wl,--no-relax,--build-id=none -T ../prueba_placa_caches/src/link.ld $< -o $@

barrido.bin: barrido.elf
	$(CROSS_COMPILE)objcopy -O binary $< $@
	test "$$(wc -c < $@)" -le 4096

barrido.bin.sha256: barrido.bin
	sha256sum $< > $@
