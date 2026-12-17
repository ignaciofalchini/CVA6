#!/usr/bin/env python3
"""Comprueba lógica RV64 con CSRs CVA6 sustituidos. NO simula cachés CVA6."""
import json,struct,subprocess,tempfile,time
from pathlib import Path
TOOL=Path('/home/nachofalchi/data/fpga-work/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-')
from analizar import EXPECTED_SUM,PATTERN,MASK
P=Path(__file__).resolve().parent
src=(P/'build/cache_probe.S').read_text()
for addr in ['0x7c0','0x7c1']:
 import re
 src=re.sub(r'^\s*csrw?i? '+addr+r',.*$', '  nop',src,flags=re.M)
src=src.replace('csrr t0, 0x7c0','andi t0, s4, 1').replace('csrr t0, 0x7c1','srli t0, s4, 1')
for csr in ['0xb03','0xb04']:
 for reg in ['t4','t5','a1','a2']:src=src.replace(f'csrr {reg}, {csr}',f'li {reg}, 0')
rows=[]
with tempfile.TemporaryDirectory(prefix='cache-logic-') as tmp:
 t=Path(tmp);(t/'logic.S').write_text(src)
 subprocess.run([str(TOOL)+'gcc','-nostdlib','-nostartfiles','-march=rv64im_zicsr_zifencei','-mabi=lp64','-mno-relax','-Wl,--build-id=none','-T',str(P/'src/link.ld'),str(t/'logic.S'),'-o',str(t/'logic.elf')],check=True)
 for mode in range(4):
  (t/'config.bin').write_bytes(struct.pack('<QQ',mode,1234+mode))
  proc=subprocess.Popen(['qemu-system-riscv64','-machine','virt','-m','1G','-bios','none','-device',f'loader,file={t}/logic.elf,cpu-num=0','-device',f'loader,file={t}/config.bin,addr=0xbfffe000','-display','none','-serial','none','-monitor','stdio'],stdin=subprocess.PIPE,stdout=(t/'monitor.log').open('w'),stderr=subprocess.PIPE,text=True)
  try:
   # Solo espera en esta simulación local, con límite de 10 s por modo.
   for n in range(50):
    dump=t/f'box{mode}_{n}.bin'
    proc.stdin.write(f'pmemsave 0xbffff000 0x200 "{dump}"\n');proc.stdin.flush();time.sleep(.1)
    if dump.exists() and dump.stat().st_size==512:
     w=struct.unpack('<64Q',dump.read_bytes())
     if w[3] in [1,MASK,MASK-1]:break
   else:
    proc.stdin.write('info registers\n');proc.stdin.flush();time.sleep(.1)
    raise RuntimeError('QEMU no terminó: '+str(mode)+' cabecera='+str(w[:8] if 'w' in locals() else 'sin dump'))
   if w[:5]!=(0x4341434845543031,1234+mode,mode,1,8):raise RuntimeError(f'Error de lógica: modo {mode}, cabecera {w[:8]}')
   if [w[20],w[25],w[30],w[35]]!=[512,512,EXPECTED_SUM,EXPECTED_SUM]:raise RuntimeError('Checksums distintos')
   data=t/f'data{mode}.bin';proc.stdin.write(f'pmemsave 0x80100000 0x10000 "{data}"\n');proc.stdin.flush()
   for n in range(20):
    if data.exists() and data.stat().st_size==65536:break
    time.sleep(.05)
   for i,(actual,) in enumerate(struct.iter_unpack('<Q',data.read_bytes())):
    if actual!=((~((0x80100000+8*i)^PATTERN))&MASK):raise RuntimeError('Dato final incorrecto')
   rows.append({'mode':mode,'logic':'PASS','cache_simulation':False})
  finally:
   proc.kill();proc.wait()
   if not rows or rows[-1]['mode']!=mode:
    print((t/'monitor.log').read_text()[-4000:]);print(proc.stderr.read())
(P/'build/logic_validation.json').write_text(json.dumps({'scope':'Lógica de programa con CSRs CVA6 sustituidos; no valida PMU ni cachés ni placa','results':rows},indent=2)+'\n')
print(rows)
