#!/usr/bin/env python3
"""Campaña aislada a 100 MHz, DDR cacheable. No accede al hardware."""
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback
import run_ddr as d
import campaign as c

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT.parent / 'implementacion_ddr'
DEADLINE = None
ATTEMPTS = [
 dict(name='cache_incremental', tag='cachedef', synth=d.DEFAULTS, impl='clone', incremental=True),
 dict(name='cache_explore_remap', tag='cachedef', synth=d.DEFAULTS, impl='Performance_ExploreWithRemap'),
 dict(name='cache_extra_timing', tag='cachedef', synth=d.DEFAULTS, impl='Performance_ExtraTimingOpt'),
 dict(name='cache_net_delay', tag='cachedef', synth=d.DEFAULTS, impl='Performance_NetDelay_high'),
 dict(name='cache_perf_remap', tag='cacheperf', synth=d.PERF, impl='Performance_ExploreWithRemap'),
 dict(name='cache_refine', tag='cachedef', synth=d.DEFAULTS, impl='Performance_RefinePlacement'),
 dict(name='cache_perf_extra', tag='cacheperf', synth=d.PERF, impl='Performance_ExtraTimingOpt'),
 dict(name='cache_area_timing', tag='cachearea', synth='Flow_AreaOptimized_high', impl='Performance_ExploreWithRemap'),
]

def protected():
    return {str(p.relative_to(BASE)):c.sha(p) for part in ['paquete_ddr_100mhz','prueba_placa_20261106','source']
            for p in sorted((BASE/part).rglob('*')) if p.is_file()}

def verify_protected():
    original=json.loads((ROOT/'protected_before.json').read_text())
    now=protected()
    if original != now:
        raise RuntimeError('Cambio en los archivos protegidos; detener y revisar')
    c.save(ROOT/'protected_verification.json',dict(status='PASS',files=len(now),checked=dt.datetime.now().astimezone().isoformat()))

def left():
    return DEADLINE-time.time()

def bounded_vivado(root,name,*args):
    remaining=int(left() - (0 if name.startswith('export') else 900))
    if remaining<60: raise TimeoutError('Se alcanzo el plazo; no se inicia otra etapa')
    logs=root/'logs';logs.mkdir(exist_ok=True)
    command=['/usr/bin/timeout','--signal=TERM','--kill-after=30s',str(remaining)+'s',c.VIVADO,
             '-mode','batch','-nojournal','-log',str(logs/f'{name}.vivado.log'),
             '-source',str(root/'code/run_ddr.tcl'),'-tclargs',*map(str,args)]
    return c.invoke(command,logs,logs/f'{name}.console.log')

def memory(root):
    while left()>1800:
        mem=dict(l.split(':',1) for l in Path('/proc/meminfo').read_text().splitlines())
        available=(int(mem['MemAvailable'].split()[0])+int(mem['SwapFree'].split()[0]))*1024
        if available>=9*1024**3:return
        c.state(root,'waiting_for_memory',free_gib=round(available/1024**3,1),deadline_epoch=DEADLINE)
        time.sleep(30)
    raise TimeoutError('Plazo alcanzado esperando memoria')

def prepare():
    if (ROOT/'source').exists():raise RuntimeError('La copia ya existe; no sobrescribir')
    c.save(ROOT/'protected_before.json',protected())
    c.state(ROOT,'freezing_validated_sources')
    c.freeze((BASE/'source').resolve(),ROOT/'source')
    # Solo cambia la política de cacheabilidad; se conserva la ROM mínima.
    rtl=ROOT/'source/corev_apu/fpga/src/ariane_kr260.sv'
    old=rtl.read_text()
    block="""`ifdef KR260_MEMORY_TEST_BOOTROM
    // Bring-up reads must reach DDR, rather than pass from cached store data.
    cfg.NrCachedRegionRules = unsigned'(0);
    cfg.CachedRegionAddrBase = '0;
    cfg.CachedRegionLength = '0;
`endif"""
    replacement="""// KR260_CACHES_ENABLED_VARIANT: DDR de CVA6 cacheable, 1 GiB.
    // El define legado no selecciona la política de cachés en esta variante.
    cfg.NrCachedRegionRules = unsigned'(1);
    cfg.CachedRegionAddrBase = 1024'({64'h8000_0000});
    cfg.CachedRegionLength = 1024'({64'h4000_0000});"""
    if old.count(block)!=1:raise RuntimeError('Bloque de cacheabilidad inesperado')
    rtl.write_text(old.replace(block,replacement))
    if not re.search(r'^\s*bootrom i_bootrom \(',rtl.read_text(),re.M):raise RuntimeError('ROM minima ausente')
    for path in [c.CAST,c.PACKAGE,Path('corev_apu/bootrom/bootrom.sv')]:
        if c.sha(ROOT/'source'/path)!=c.sha(BASE/'source'/path):raise RuntimeError('Cambio fuera del alcance')
    csr=(ROOT/'source/core/csr_regfile.sv').read_text()
    for cache in ['icache','dcache']:
        if not re.search(cache+r"_q\s*<=.*1'b1",csr):raise RuntimeError('Cache no habilitada al reset')
    project_dir=(ROOT/'source'/c.PROJECT).parent
    for stale in ['ariane_kr260_debug.gen/sources_1/bd/kr260_ps_ddr_bd','ariane_kr260_debug.ip_user_files/bd/kr260_ps_ddr_bd']:
        shutil.rmtree(project_dir/stale,ignore_errors=True)
    (ROOT/'reference').mkdir()
    shutil.copy2(BASE/'paquete_ddr_100mhz/kr260_top_ddr_closed.dcp',ROOT/'reference/cast3_cerrado.dcp')
    shutil.copytree(BASE/'programas',ROOT/'programas')
    import difflib
    (ROOT/'cache_change.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),rtl.read_text().splitlines(True),fromfile='validated/ariane_kr260.sv',tofile='cacheable/ariane_kr260.sv')))
    c.save(ROOT/'manifest.json',dict(started=dt.datetime.now().astimezone().isoformat(),deadline_epoch=DEADLINE,
       deadline_local=dt.datetime.fromtimestamp(DEADLINE).astimezone().isoformat(),frequency_mhz=100,
       source=str(BASE/'source'),caches='DDR cacheable 0x80000000..0xBFFFFFFF; I/D enabled at reset',
       rom='ROM minima sin cambios',board_programming=False,hardware_validated=False,attempts=ATTEMPTS,
       reference_sha256=c.sha(ROOT/'reference/cast3_cerrado.dcp'),
       code={p.name:c.sha(p) for p in (ROOT/'code').iterdir() if p.is_file()}))
    verify_protected()
    c.state(ROOT,'preflight',frequency_mhz=100)
    d.preflight(ROOT,100)
    verify_protected()

def main():
    global DEADLINE
    DEADLINE=time.time()+8*3600
    d.vivado=bounded_vivado;d.wait_for_memory=memory
    rows=[]
    with (ROOT/'.run.lock').open('a') as local,Path(f'/tmp/cva6-fpu100-{os.getuid()}.lock').open('a') as shared:
        fcntl.flock(local,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            try:fcntl.flock(shared,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if left()<1800:raise TimeoutError('Plazo esperando otra campaña Vivado')
                c.state(ROOT,'waiting_for_other_campaign');time.sleep(30)
        prepare()
        for attempt in ATTEMPTS:
            if left()<1800:break
            if shutil.disk_usage(ROOT).free<10*1024**3:raise RuntimeError('Menos de 10 GiB libres')
            c.state(ROOT,'running',attempt=attempt['name'],frequency_mhz=100,deadline_epoch=DEADLINE,results=rows)
            row=d.run_attempt(ROOT,100,attempt);rows.append(row)
            d.summary(ROOT,rows,'running: caches habilitadas, 100 MHz')
            verify_protected()
            if row['vivado_returncode'] in [124,137]:break
            if row['status']=='invalid':
                # Una síntesis rota no se resuelve repitiendo implementaciones.
                checkpoint=list((ROOT/'source'/c.PROJECT).parent.glob('*.runs/s100_*/kr260_top.dcp'))
                if not checkpoint:raise RuntimeError('Fallo de herramienta/sintesis; revisar log antes de continuar')
                continue
            if row['status']=='timing_passed':
                c.state(ROOT,'exporting',attempt=attempt['name'],frequency_mhz=100,results=rows)
                package=d.export(ROOT,100,attempt['name'])
                (package/'LEEME.md').write_text('# Variante DDR cacheable a 100 MHz\n\nCierre STA; NO validado en placa. ROM mínima y CAST3 conservados.\nDDR cacheable e I/D habilitadas al reset. El test de memoria adjunto ya no demuestra por sí solo acceso directo a DDR.\nAntes de placa, revisar coherencia con ARM y buzón; no reutilizar el procedimiento sin revisar mantenimiento de caché.\n')
                files=[p for p in package.iterdir() if p.is_file() and p.name!='SHA256SUMS.txt']
                (package/'SHA256SUMS.txt').write_text(''.join(c.sha(p)+'  '+p.name+'\n' for p in sorted(files)))
                verify_protected();d.summary(ROOT,rows,'complete: caches habilitadas, 100 MHz; hardware pendiente')
                c.state(ROOT,'complete',frequency_mhz=100,package=str(package),validated_on_hardware=False,results=rows)
                return 0
        verify_protected();d.summary(ROOT,rows,'complete_without_closure: limite de tiempo o estrategias agotadas')
        c.state(ROOT,'complete_without_closure',results=rows,validated_on_hardware=False)
        return 3

if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:
        c.state(ROOT,'interrupted');sys.exit(130)
    except Exception as exc:
        traceback.print_exc();c.state(ROOT,'needs_review',error=str(exc));sys.exit(2)
