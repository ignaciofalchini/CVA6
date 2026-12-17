#!/usr/bin/env python3
import hashlib,json,subprocess
from pathlib import Path
P=Path(__file__).resolve().parent
TOOL=Path('/home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-')
MASK=(1<<64)-1
checksum=sum(a^0x55aa55aa55aa55aa for a in range(0x80100000,0x80101000,8))&MASK
src=(P/'src/cache_probe.S').read_text().replace('CHECKSUM_REFERENCE',hex(checksum))
(P/'build/cache_probe.S').write_text(src)
flags=['-nostdlib','-nostartfiles','-static','-march=rv64im_zicsr_zifencei','-mabi=lp64','-mno-relax','-Wl,--no-relax','-Wl,--build-id=none','-T',str(P/'src/link.ld')]
subprocess.run([str(TOOL)+'gcc',*flags,str(P/'build/cache_probe.S'),'-o',str(P/'build/cache_probe.elf')],check=True)
subprocess.run([str(TOOL)+'objcopy','-O','binary',str(P/'build/cache_probe.elf'),str(P/'build/cache_probe.bin')],check=True)
with (P/'build/cache_probe.dis').open('w') as f:subprocess.run([str(TOOL)+'objdump','-d',str(P/'build/cache_probe.elf')],stdout=f,check=True)
with (P/'build/symbols.txt').open('w') as f:subprocess.run([str(TOOL)+'nm','-n',str(P/'build/cache_probe.elf')],stdout=f,check=True)
import struct
assert struct.unpack_from('<Q',(P/'build/cache_probe.elf').read_bytes(),24)[0]==0x80000000
assert (P/'build/cache_probe.bin').read_bytes()[:4]==bytes.fromhex('73504030')
meta=dict(entry='0x80000000',expected_checksum=checksum,buffer_ps=hex(0x800100000),bytes=65536,status='COMPILED_ONLY_NOT_HARDWARE_VALIDATED',toolchain=subprocess.check_output([str(TOOL)+'gcc','--version'],text=True).splitlines()[0])
(P/'build/build.json').write_text(json.dumps(meta,indent=2)+'\n')
print(json.dumps(meta,indent=2))
