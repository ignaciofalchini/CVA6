#!/usr/bin/env python3
"""Campaña CAST2 -> CAST3 a 100 MHz, en copias privadas del proyecto KR260."""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
REPO = Path('/home/nachofalchi/data/fpga-work/cva6-equipo')
PROJECT = Path('corev_apu/fpga/ariane_kr260_debug/ariane_kr260_debug.xpr')
VIVADO = '/home/nachofalchi/data/fpga-work/Xilinx/2026.1/Vivado/bin/vivado'
PACKAGE = Path('core/include/ariane_pkg.sv')
CAST = Path('core/cvfpu/src/fpnew_cast_multi.sv')
CODE = ('campaign.py', 'run_variant.tcl', 'timing_result.py', 'test_timing_result.py',
        'verify_cast.py', 'verify_cast_tb.sv', 'allowed_constant_clock_pins.json',
        'test_campaign.py', 'lanzar.sh')
EXCLUDE = {'.git', '.Xil', '__pycache__', 'software', 'xilinx'}
TEXT = {'.xpr', '.xml', '.bd', '.xci', '.tcl', '.xdc', '.v', '.sv', '.svh', '.vh',
        '.vhd', '.vhdl', '.json', '.prj'}
INPUTS = {'.sv', '.svh', '.v', '.vh', '.vhd', '.vhdl', '.xdc', '.xci', '.bd',
          '.mem', '.mif', '.hex', '.coe'}


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + '.partial')
    partial.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    partial.replace(path)


def state(root, status, **details):
    data = dict(status=status, updated=dt.datetime.now().astimezone().isoformat(), **details)
    save(root / 'state.json', data)
    print(json.dumps(data, ensure_ascii=False), flush=True)


def ignored(directory, names):
    return [n for n in names if n in EXCLUDE or n.endswith(('.cache', '.runs', '.sim',
            '.zip', '.tar.gz', '.tar.xz', '.tar.zst', '.log', '.jou', '.str'))]


def relocate(root, old, new):
    for path in root.rglob('*'):
        if path.is_file() and path.suffix.lower() in TEXT:
            try:
                data = path.read_text()
            except UnicodeError:
                continue
            replacement = data.replace(str(old), str(new))
            if replacement != data:
                path.write_text(replacement)


def inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob('*')) if p.is_file()}


def freeze(repo, destination):
    """Copy working files including local changes; never share writable inodes."""
    originals = {}
    def copy(src, dst):
        path = Path(src)
        if not path.resolve().is_relative_to(repo):
            raise RuntimeError(f'Enlace fuera del repositorio: {path}')
        before = sha(path)
        shutil.copy2(path, dst)
        if sha(dst) != before:
            raise RuntimeError(f'Fuente cambió durante la copia: {path}')
        originals[str(path)] = before
        return dst
    destination.mkdir()
    for directory in ('core', 'vendor', 'common', 'config', 'corev_apu'):
        shutil.copytree(repo / directory, destination / directory, ignore=ignored,
                        copy_function=copy, ignore_dangling_symlinks=True)
    if any(sha(p) != digest for p, digest in originals.items()):
        raise RuntimeError('Las fuentes cambiaron durante la captura; usar otra salida.')
    relocate(destination, repo, destination)
    # These historical constraints live outside the repo. Freeze their contents
    # inside the snapshot as well, even though the new run has its own set.
    xpr = destination / PROJECT
    tree = ET.parse(xpr)
    for node in tree.findall('.//File'):
        value = node.get('Path', '')
        if value.startswith('$PPRDIR/'):
            original = ((repo / PROJECT).parent / value[len('$PPRDIR/'):]).resolve()
            if not original.is_relative_to(repo):
                if not original.is_file() or original.suffix != '.xdc':
                    raise RuntimeError(f'Dependencia externa inesperada: {original}')
                target = destination / '.automation_external' / original.name
                target.parent.mkdir(exist_ok=True)
                shutil.copy2(original, target)
                node.set('Path', str(target))
    # New top-level runs must not inherit old incremental top checkpoints.
    for node in tree.findall('.//GeneratedRun'):
        for parent in tree.iter():
            if node in list(parent):
                parent.remove(node)
                break
    tree.write(xpr, encoding='UTF-8', xml_declaration=True)
    return originals


def patch_latency(repo, count):
    path = repo / PACKAGE
    data = path.read_text()
    pattern = r"(localparam int unsigned LAT_CONV\s*=\s*'d)2(\s*;)"
    data, n = re.subn(pattern, lambda m: m[1] + str(count) + m[2], data)
    if n != 1:
        raise RuntimeError('Se esperaba exactamente LAT_CONV=2 en el snapshot.')
    path.write_text(data)


def input_inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob('*'))
            if p.is_file() and p.suffix.lower() in INPUTS}


def variant(root, count):
    target = root / f'cast{count}' / 'source'
    if target.exists():
        record = json.loads((target.parent / 'variant.json').read_text())
        if record['cast_regs'] != count or input_inventory(target) != record['input_files']:
            raise RuntimeError(f'Las entradas de CAST{count} cambiaron o están incompletas.')
        return target
    shutil.copytree(root / 'source_snapshot', target)
    relocate(target, root / 'source_snapshot', target)
    patch_latency(target, count)
    save(target.parent / 'variant.json', dict(cast_regs=count,
         allocation=[0, 1, 1] if count == 2 else [1, 1, 1],
         latency_added_cycles=count - 2, package_sha256=sha(target / PACKAGE),
         cast_sha256=sha(target / CAST), input_files=input_inventory(target),
         change='LAT_CONV=2' if count == 2 else 'LAT_CONV 2 -> 3'))
    return target


def invoke(command, cwd, log):
    log.parent.mkdir(parents=True, exist_ok=True)
    if log.exists():
        log.rename(log.with_name(log.name + '.' + dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')))
    with log.open('w') as output:
        child = subprocess.Popen(command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        def stop(signum, frame):
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            raise KeyboardInterrupt
        old = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
        try:
            return child.wait()
        finally:
            for sig, handler in old.items():
                signal.signal(sig, handler)


def vivado(root, config, mode, count):
    source = variant(root, count)
    output = source.parent / 'reports'
    output.mkdir(exist_ok=True)
    command = [config['vivado'], '-mode', 'batch', '-nojournal', '-log',
               str(output / f'{mode}.vivado.log'), '-source', str(root / 'code/run_variant.tcl'),
               '-tclargs', mode, str(source / PROJECT), str(source), str(output),
               str(count), str(config['synth_threads']), str(config['impl_threads'])]
    return invoke(command, output, output / f'{mode}.console.log')


def check_manifest(root):
    manifest = json.loads((root / 'manifest.json').read_text())
    if inventory(root / 'source_snapshot') != manifest['snapshot_files']:
        raise RuntimeError('El snapshot fue modificado; no se mezclarán versiones.')
    for name, digest in manifest['code'].items():
        if sha(root / 'code' / name) != digest or sha(HERE / name) != digest:
            raise RuntimeError('El código cambió; usar el código congelado o una salida nueva.')
    return manifest


def prepare(root, args):
    if (root / 'manifest.json').exists():
        if (root / 'comparison.json').exists() or list(root.glob('cast*/reports/run.console.log*')):
            raise RuntimeError('Esta campaña ya inició ejecución; conservarla y usar otra salida.')
        previous = json.loads((root / 'state.json').read_text())['status']
        if previous not in {'prepared', 'needs_review', 'vivado_preflight',
                            'functional_verification', 'freezing_sources'}:
            raise RuntimeError(f'No se puede preparar desde el estado {previous}.')
        manifest = check_manifest(root)
        config = manifest['config']
    else:
        if any(p.name != '.campaign.lock' for p in root.iterdir()):
            raise RuntimeError('Salida no vacía sin manifiesto; elegir una carpeta nueva.')
        config = dict(repo=str(args.repo.resolve()), vivado=str(Path(args.vivado).resolve()),
                      period_ns=10.0, variants=[2, 3], synth_threads=2, impl_threads=4,
                      jobs=1, implementation='same strategy/settings as frozen impl_1',
                      fallback='completed valid STA violation only', board_programming=False)
        if not Path(config['vivado']).is_file():
            raise RuntimeError('No se encontró Vivado.')
        state(root, 'freezing_sources')
        code = root / 'code'
        code.mkdir()
        for name in CODE:
            shutil.copy2(HERE / name, code / name)
        original_hashes = freeze(args.repo.resolve(), root / 'source_snapshot')
        manifest = dict(config=config, original_files=original_hashes,
                        snapshot_files=inventory(root / 'source_snapshot'),
                        code={n: sha(code / n) for n in CODE})
        save(root / 'manifest.json', manifest)
    for count in (2, 3):
        verification = root / f'verification_cast{count}'
        marker = verification / 'verification.json'
        if marker.exists() and json.loads(marker.read_text()).get('status') == 'PASS':
            continue
        if verification.exists():
            raise RuntimeError(f'Verificación anterior incompleta: {verification}; elegir otra campaña.')
        state(root, 'functional_verification', cast_regs=count)
        command = [sys.executable, str(root / 'code/verify_cast.py'), '--repo',
                   str(root / 'source_snapshot'), '--cast-regs', str(count), '--output', str(verification)]
        rc = invoke(command, root, root / f'verification_cast{count}.log')
        if rc or not marker.exists() or json.loads(marker.read_text()).get('status') != 'PASS':
            raise RuntimeError(f'Falló verificación funcional CAST{count}.')
    state(root, 'vivado_preflight', cast_regs=2)
    if vivado(root, config, 'preflight', 2):
        raise RuntimeError('Falló preflight Vivado; ver cast2/reports/preflight.console.log.')
    variant(root, 2)  # Verify inputs are still identical after Vivado preflight.
    manifest['verification'] = {f'verification_cast{n}/verification.json':
                               sha(root / f'verification_cast{n}/verification.json') for n in (2, 3)}
    manifest['prepared_project_sha256'] = sha(root / 'cast2/source' / PROJECT)
    save(root / 'manifest.json', manifest)
    state(root, 'prepared', synthesis_started=False, implementation_started=False)


def run(root):
    from timing_result import classify_reports
    manifest = check_manifest(root)
    current = json.loads((root / 'state.json').read_text())
    if current['status'] != 'prepared':
        raise RuntimeError('La campaña debe estar preparada. No se reutilizan corridas incompletas.')
    verified = manifest.get('verification', {})
    if len(verified) != 2 or any(sha(root / p) != digest for p, digest in verified.items()):
        raise RuntimeError('Faltan verificaciones funcionales íntegras de las dos variantes.')
    if sha(root / 'cast2/source' / PROJECT) != manifest.get('prepared_project_sha256'):
        raise RuntimeError('La configuración del proyecto preparado fue modificada.')
    # One campaign from this installation at a time, even with distinct outputs.
    with Path(f'/tmp/cva6-fpu100-{os.getuid()}.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = []
        for count in (2, 3):
            if shutil.disk_usage(root).free < 8 * 1024**3:
                raise RuntimeError('Menos de 8 GiB libres; campaña detenida conservando resultados.')
            state(root, 'running', cast_regs=count)
            rc = vivado(root, manifest['config'], 'run', count)
            folder = root / f'cast{count}' / 'reports'
            result = classify_reports(folder, expected_period=10.0) if rc == 0 else dict(
                status='invalid', fallback_allowed=False, reasons=[f'Vivado exit {rc}'])
            result = dict(result)
            result.update(cast_regs=count, vivado_returncode=rc)
            rows.append(result)
            save(folder / 'result.json', result)
            save(root / 'comparison.json', rows)
            if result['status'] == 'timing_passed':
                state(root, 'complete', winner=f'CAST{count}', results=rows)
                return 0
            if result['status'] != 'timing_failed' or not result.get('fallback_allowed'):
                state(root, 'needs_review', results=rows)
                return 2
            if count == 2:
                state(root, 'fallback_to_cast3', reason='CAST2 completed valid STA with violations')
        state(root, 'complete_without_closure', winner=None, results=rows)
        return 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'prepare', 'run', 'status'])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repo', type=Path, default=REPO)
    parser.add_argument('--vivado', default=VIVADO)
    args = parser.parse_args()
    root = args.output.resolve()
    if args.action == 'plan':
        print(json.dumps(dict(output=str(root), sequence=['CAST2 0/1/1 at 10 ns',
              'if valid STA fails: CAST3 1/1/1 at 10 ns'],
              original_repo_modified=False, board_programming=False,
              prepare='snapshot + both functional tests + Vivado preflight, no synthesis'), indent=2))
        return 0
    if args.action == 'status':
        print((root / 'state.json').read_text())
        return 0
    if root.is_relative_to(args.repo.resolve()):
        parser.error('La salida debe estar fuera del repositorio original.')
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.campaign.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Esta campaña está ocupada; no se modificó su estado.', file=sys.stderr)
            return 2
        try:
            if args.action == 'prepare':
                prepare(root, args)
                return 0
            return run(root)
        except KeyboardInterrupt:
            state(root, 'interrupted')
            return 130
        except Exception as exc:
            state(root, 'needs_review', error=str(exc))
            return 2


if __name__ == '__main__':
    raise SystemExit(main())
