#!/usr/bin/env python3
"""Implementacion de CAST3 con la ROM minima, para ejecutar programas desde la DDR.

Prueba varias estrategias a 100 MHz hasta cerrar timing y, si no cierra a tiempo,
pasa a 90,9 MHz. Al cerrar genera BIT, LTX, XSA y FSBL. Nunca programa la placa.
"""
import argparse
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
import zipfile

import campaign as c
from timing_result import classify_reports

HERE = Path(__file__).resolve().parent
REPO = Path('/home/nachofalchi/data/fpga-work/cva6-equipo')
FILES = ('run_ddr.py', 'run_ddr.tcl', 'lanzar_ddr.sh', 'campaign.py', 'timing_result.py',
         'allowed_constant_clock_pins.json', 'compilar_fsbl_100.py', 'generar_fsbl_100.tcl')
CLOSED_DCP = Path('/home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/recuperacion_20261104/cast3/reports/final.dcp')
CLOSED_SHA = '4c7dadcac240b21a39a95c4d05d8b75e30ec60f06724ed731e8895a94025edae'
RTL_SHA = {c.CAST: 'a617728ffbc2f957c90d766365d6da3f6210dadeffd87d23242239118b8b3be2',
           c.PACKAGE: '607a09cc259b3077e008785581160e1f35f93162973fd252451ed1a31296a7c7'}
DEFAULTS = 'Vivado Synthesis Defaults'
PERF = 'Flow_PerfOptimized_high'
# minutos: estimacion para decidir si un intento alcanza antes del cambio a 90,9 MHz.
ATTEMPTS = {
    100: [dict(name='incremental_cast3', tag='def', synth=DEFAULTS, impl='clone', incremental=True, minutes=70),
          dict(name='explore_remap', tag='def', synth=DEFAULTS, impl='clone', minutes=90),
          dict(name='extra_timing', tag='def', synth=DEFAULTS, impl='Performance_ExtraTimingOpt', minutes=90),
          dict(name='net_delay_high', tag='def', synth=DEFAULTS, impl='Performance_NetDelay_high', minutes=90),
          dict(name='synth_perf_remap', tag='perf', synth=PERF, impl='clone', minutes=110),
          dict(name='refine_placement', tag='def', synth=DEFAULTS, impl='Performance_RefinePlacement', minutes=90)],
    91: [dict(name='explore_remap_91', tag='def', synth=DEFAULTS, impl='clone', minutes=110),
         dict(name='extra_timing_91', tag='def', synth=DEFAULTS, impl='Performance_ExtraTimingOpt', minutes=90)],
}
PERIOD = {100: 10.0, 91: 11.0}
PL0 = {100: r'0x01010A00U', 91: r'0x01010B00U'}
MIN_MEMORY = 9 * 1024**3


def vivado(root, name, *args):
    logs = root / 'logs'
    logs.mkdir(exist_ok=True)
    command = [c.VIVADO, '-mode', 'batch', '-nojournal', '-log', str(logs / f'{name}.vivado.log'),
               '-source', str(root / 'code/run_ddr.tcl'), '-tclargs', *map(str, args)]
    return c.invoke(command, logs, logs / f'{name}.console.log')


def wait_for_memory(root):
    while True:
        info = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
        free = (int(info['MemAvailable'].split()[0]) + int(info['SwapFree'].split()[0])) * 1024
        if free >= MIN_MEMORY:
            return
        c.state(root, 'waiting_for_memory', free_gib=round(free / 1024**3, 1))
        time.sleep(120)


def psu_ok(root, mhz):
    found = list((root / 'source').rglob('kr260_ps_ddr_bd_zynq_ultra_ps_e_0_0/psu_init.c'))
    if len(found) != 1 or not re.search(r'0x013F3F07U,\s*' + PL0[mhz], found[0].read_text()):
        raise RuntimeError(f'El psu_init generado no corresponde a {mhz} MHz: {found}')


def preflight(root, mhz):
    rc = vivado(root, f'preflight_{mhz}', 'preflight', root / 'source' / c.PROJECT, root / 'config', mhz)
    if rc:
        raise RuntimeError(f'Preflight de {mhz} MHz termino con {rc}; ver logs/preflight_{mhz}.console.log')
    psu_ok(root, mhz)


def prepare(root, deadline):
    if root.exists():
        raise RuntimeError('La salida ya existe; conservarla y elegir otra.')
    root.mkdir()
    (root / 'code').mkdir()
    for name in FILES:
        shutil.copy2(HERE / name, root / 'code' / name)
    c.state(root, 'freezing_sources')
    c.freeze(REPO, root / 'source')
    # Los productos generados del BD pueden venir de otra frecuencia y bloquean el PS.
    project_dir = (root / 'source' / c.PROJECT).parent
    for stale in ('ariane_kr260_debug.gen/sources_1/bd/kr260_ps_ddr_bd',
                  'ariane_kr260_debug.ip_user_files/bd/kr260_ps_ddr_bd'):
        shutil.rmtree(project_dir / stale, ignore_errors=True)
    for path, digest in RTL_SHA.items():
        if c.sha(root / 'source' / path) != digest:
            raise RuntimeError(f'El RTL difiere del que cerro timing: {path}')
    rom = root / 'source/corev_apu/fpga/src/ariane_kr260.sv'
    if not re.search(r'^\s*bootrom i_bootrom \(', rom.read_text(), re.M):
        raise RuntimeError('ariane_kr260.sv no instancia la ROM minima.')
    if c.sha(CLOSED_DCP) != CLOSED_SHA:
        raise RuntimeError('El DCP de referencia cambio.')
    (root / 'reference').mkdir()
    shutil.copy2(CLOSED_DCP, root / 'reference/cast3_cerrado.dcp')
    programs = root / 'programas'
    programs.mkdir()
    make = subprocess.run(['make', '-s', '-C', str(REPO / 'corev_apu/fpga/software/kr260_ps_boot/programas'),
                           f'OUT={programs}'], capture_output=True, text=True)
    if make.returncode or not (programs / 'memory_test_ddr.bin').is_file():
        raise RuntimeError('No compilo memory_test_ddr: ' + make.stderr[-500:])
    c.state(root, 'preflight', frequency_mhz=100)
    preflight(root, 100)
    c.save(root / 'manifest.json', dict(
        repo_head=subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
        repo_branch='feature/kr260-programas-ddr', rom='corev_apu/bootrom/bootrom.sv', caches='apagadas (KR260_MEMORY_TEST_BOOTROM)',
        rtl=dict((str(k), v) for k, v in RTL_SHA.items()), attempts=ATTEMPTS, fallback_start=deadline.isoformat(),
        board_programming=False, code={n: c.sha(root / 'code' / n) for n in FILES}))
    c.state(root, 'prepared', frequency_mhz=100)


def run_attempt(root, mhz, attempt):
    folder = root / 'attempts' / attempt['name']
    folder.parent.mkdir(exist_ok=True)
    wait_for_memory(root)
    incremental = root / 'reference/cast3_cerrado.dcp' if attempt.get('incremental') else '-'
    started = time.time()
    rc = vivado(root, attempt['name'], 'intento', root / 'source' / c.PROJECT, folder, mhz, attempt['tag'],
                attempt['synth'], attempt['name'], attempt['impl'], incremental)
    row = dict(name=attempt['name'], frequency_mhz=mhz, synth=attempt['synth'], impl=attempt['impl'],
               incremental=bool(attempt.get('incremental')), vivado_returncode=rc,
               minutes=round((time.time() - started) / 60, 1))
    result = classify_reports(folder, expected_period=PERIOD[mhz]) if rc == 0 else dict(
        status='invalid', reasons=[f'Vivado termino con {rc}'], metrics={})
    row['status'] = result['status']
    row['reasons'] = result.get('reasons', [])
    row.update({k: result.get('metrics', {}).get(k) for k in
                ('wns_ns', 'tns_ns', 'setup_failing_endpoints', 'whs_ns', 'hold_failing_endpoints')})
    c.save(folder / 'result.json', result)
    return row


def export(root, mhz, attempt_name):
    folder = root / 'attempts' / attempt_name
    package = root / f'paquete_ddr_{mhz}mhz'
    rc = vivado(root, f'export_{mhz}', 'export', folder, package, mhz)
    if rc:
        raise RuntimeError(f'La exportacion termino con {rc}; ver logs/export_{mhz}.console.log')
    xsa = package / f'kr260_cva6_{mhz}mhz.xsa'
    with zipfile.ZipFile(xsa) as archive:
        if not re.search(r'0x013F3F07U,\s*' + PL0[mhz], archive.read('psu_init.c').decode()):
            raise RuntimeError('El psu_init del XSA no corresponde a la frecuencia.')
    shutil.copy2(folder / 'final.dcp', package / 'kr260_top_ddr_closed.dcp')
    shutil.copy2(root / 'programas/memory_test_ddr.bin', package / 'memory_test_ddr.bin')
    reports = package / 'reportes'
    reports.mkdir(exist_ok=True)
    for name in ('timing_summary.rpt', 'route_status.rpt', 'result.json', 'run_settings.txt'):
        shutil.copy2(folder / name, reports / name)
    fsbl = subprocess.run([sys.executable, str(root / 'code/compilar_fsbl_100.py'), '--paquete', str(package),
                           '--mhz', str(mhz)], capture_output=True, text=True)
    (root / 'logs' / f'fsbl_{mhz}.log').write_text(fsbl.stdout + fsbl.stderr)
    if fsbl.returncode:
        raise RuntimeError(f'El FSBL termino con {fsbl.returncode}; ver logs/fsbl_{mhz}.log')
    return package


def summary(root, rows, final):
    lines = ['# Resultado de la corrida nocturna', '', f'Estado: **{final}**', '',
             '| Intento | MHz | Estado | WNS ns | TNS ns | Setup que falla | Minutos |', '|---|---:|---|---:|---:|---:|---:|']
    for r in rows:
        lines.append(f"| {r['name']} | {r['frequency_mhz']} | {r['status']} | {r.get('wns_ns')} | {r.get('tns_ns')} | {r.get('setup_failing_endpoints')} | {r['minutes']} |")
    (root / 'RESUMEN.md').write_text('\n'.join(lines) + '\n')
    c.save(root / 'resultados.json', rows)


def closes(root, rows, mhz, deadline, stop_at):
    """Prueba intentos a esta frecuencia hasta cerrar; devuelve el nombre o None."""
    for attempt in ATTEMPTS[mhz]:
        now = dt.datetime.now().astimezone()
        estimate = now + dt.timedelta(minutes=attempt['minutes'])
        limit = deadline if mhz == 100 else stop_at
        if estimate > limit:
            rows.append(dict(name=attempt['name'], frequency_mhz=mhz, status='omitido_por_tiempo', minutes=0))
            summary(root, rows, 'running')
            continue
        if shutil.disk_usage(root).free < 8 * 1024**3:
            raise RuntimeError('Menos de 8 GiB libres; corrida detenida conservando resultados.')
        c.state(root, 'running', frequency_mhz=mhz, attempt=attempt['name'], results=rows)
        row = run_attempt(root, mhz, attempt)
        rows.append(row)
        summary(root, rows, 'running')
        if row['status'] == 'timing_passed':
            return attempt['name']
    return None


def run(root, deadline, stop_at):
    with (root / '.run.lock').open('a') as local, Path(f'/tmp/cva6-fpu100-{os.getuid()}.lock').open('a') as shared:
        fcntl.flock(local, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(shared, fcntl.LOCK_EX)
        rows = []
        for mhz in (100, 91):
            if mhz == 91:
                c.state(root, 'preflight', frequency_mhz=91, results=rows)
                preflight(root, 91)
            winner = closes(root, rows, mhz, deadline, stop_at)
            if winner:
                c.state(root, 'exporting', frequency_mhz=mhz, attempt=winner, results=rows)
                package = export(root, mhz, winner)
                summary(root, rows, f'complete: {mhz} MHz con {winner}')
                c.state(root, 'complete', frequency_mhz=mhz, attempt=winner, package=str(package),
                        validated_on_hardware=False, results=rows)
                return 0
        summary(root, rows, 'complete_without_closure')
        c.state(root, 'complete_without_closure', results=rows)
        return 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'run'])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fallback', help='Hora ISO: no empezar intentos a 100 MHz que terminen despues.')
    parser.add_argument('--stop', help='Hora ISO: no empezar intentos a 90,9 MHz que terminen despues.')
    args = parser.parse_args()
    root = args.output.resolve()
    deadline = dt.datetime.fromisoformat(args.fallback).astimezone()
    if args.action == 'prepare':
        prepare(root, deadline)
        return 0
    stop_at = dt.datetime.fromisoformat(args.stop).astimezone()
    try:
        return run(root, deadline, stop_at)
    except KeyboardInterrupt:
        c.state(root, 'interrupted')
        return 130
    except Exception as exc:
        c.state(root, 'needs_review', error=str(exc))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
