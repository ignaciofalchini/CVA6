#!/usr/bin/env python3
"""Compila el FSBL de 100 o 91 MHz con el parche de reset, desde el XSA del paquete.

Solo genera software en una carpeta nueva; no se conecta a la placa. Compara el
resultado con el FSBL de 91 MHz: lo unico que puede cambiar es el divisor de PL0.
"""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
_parser = argparse.ArgumentParser(description=__doc__)
_parser.add_argument('--paquete', type=Path, default=HERE / 'paquete_100mhz_desde_cast3')
_parser.add_argument('--mhz', type=int, choices=(100, 91), default=100)
_args = _parser.parse_args()
PACKAGE = _args.paquete.resolve()
MHZ = _args.mhz
DIVISOR, FREQUENCY, PL0_VALUE, PL0_OTHER = {100: (10, 99.999001, '0x01010A00', '0x01010B00'),
                                            91: (11, 90.90818, '0x01010B00', '0x01010A00')}[MHZ]
XSA = PACKAGE / f'kr260_cva6_{MHZ}mhz.xsa'
BUILD = PACKAGE / f'fsbl_{MHZ}mhz'
GENERATED = BUILD / 'generated'
ELF = PACKAGE / f'kr260_fsbl_{MHZ}mhz_patched.elf'
FPGA = Path('/home/nachofalchi/data/fpga-work')
XSDB = FPGA / 'Xilinx/2026.1/Vitis/bin/xsdb'
BOOT = FPGA / 'cva6-equipo/corev_apu/fpga/software/kr260_ps_boot'
PATCH = BOOT / 'scripts/patch_fsbl.py'
TOOLCHAIN = BOOT / 'build/toolchain/arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-elf/bin'
FSBL91 = FPGA / 'operacion/cva6_ops/fsbl91/build_20261029_1831'
PL0_LINES = r'PL0_REF_CTRL_DIVISOR0|0x013F3F07U'
PL0_WRITE = r'PSU_Mask_Write\s*\(\s*CRL_APB_PL0_REF_CTRL_OFFSET\s*,\s*0x013F3F07U\s*,\s*' + PL0_VALUE + r'U\s*\)'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fail(message):
    print(f'ERROR: {message}', file=sys.stderr)
    raise SystemExit(2)


def run(name, command, env=None):
    with (BUILD / f'{name}.log').open('w') as log:
        rc = subprocess.run(command, cwd=BUILD, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    if rc:
        fail(f'{name} termino con {rc}; ver fsbl_100mhz/{name}.log')


def changed_lines(old, new):
    return [line for line in difflib.unified_diff(Path(old).read_text().splitlines(),
                                                  Path(new).read_text().splitlines(), lineterm='', n=0)
            if not line.startswith(('---', '+++', '@@'))]


def disassembly(elf):
    objdump = TOOLCHAIN / 'aarch64-none-elf-objdump'
    text = subprocess.run([str(objdump), '-d', str(elf)], check=True, capture_output=True, text=True).stdout
    return [line for line in text.splitlines() if re.match(r'\s*[0-9a-f]+:\t', line)]


def loaded_sections(elf):
    objdump = TOOLCHAIN / 'aarch64-none-elf-objdump'
    text = subprocess.run([str(objdump), '-h', str(elf)], check=True, capture_output=True, text=True).stdout
    return re.findall(r'^\s*\d+\s+(\S+)\s+[0-9a-f]+.*\n\s+.*\bALLOC\b', text, re.M)


def section_bytes(elf, name):
    objcopy = TOOLCHAIN / 'aarch64-none-elf-objcopy'
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / 'section.bin'
        subprocess.run([str(objcopy), '-O', 'binary', f'--only-section={name}', str(elf), str(output)], check=True)
        return output.read_bytes()


def check_sections_against_91(old_elf, new_elf):
    """Devuelve los bytes de datos distintos; solo admite la fecha de compilacion."""
    names = loaded_sections(new_elf)
    if not names or names != loaded_sections(old_elf):
        fail('Las secciones cargadas difieren del FSBL de 91 MHz.')
    build_date = re.compile(rb'\d\d:\d\d:\d\d\0[A-Z][a-z]{2} [ \d]\d \d{4}\0')
    date_bytes = 0
    for name in names:
        old, new = section_bytes(old_elf, name), section_bytes(new_elf, name)
        if len(old) != len(new):
            fail(f'{name} cambio de tamano.')
        differing = [i for i, (x, y) in enumerate(zip(old, new)) if x != y]
        if name == '.text':
            expected = 2 if MHZ == 100 else 0
            if len(differing) != expected:
                fail(f'.text difiere en {len(differing)} bytes; se esperaban {expected}.')
        elif name == '.rodata':
            spans = [m.span() for m in build_date.finditer(old)]
            if spans != [m.span() for m in build_date.finditer(new)] or len(spans) != 1:
                fail('No se pudo ubicar la fecha de compilacion en .rodata.')
            if any(not spans[0][0] <= i < spans[0][1] for i in differing):
                fail('.rodata difiere fuera de la fecha de compilacion.')
            date_bytes = len(differing)
        elif differing:
            fail(f'{name} difiere del FSBL de 91 MHz.')
    return date_bytes


def main():
    if BUILD.exists() or ELF.exists():
        fail('Ya existe el FSBL de 100 MHz; conservarlo y no repetir.')
    xsa_before = sha(XSA)
    # HSI extrae el XSA junto al archivo que abre; con una copia no ensucia el paquete.
    inputs = BUILD / 'inputs'
    inputs.mkdir(parents=True)
    shutil.copy2(XSA, inputs / XSA.name)
    env = dict(os.environ, PATH=f'{TOOLCHAIN}:{os.environ["PATH"]}')

    run('hsi', ['nice', '-n', '15', str(XSDB), str(HERE / 'generar_fsbl_100.tcl'), str(inputs / XSA.name), str(GENERATED)])
    bsp = GENERATED / 'zynqmp_fsbl_bsp/Makefile'
    text = bsp.read_text()
    if '-j 6 --no-print-directory par_libs' not in text:
        fail('El Makefile generado cambio; no se limita a un trabajo.')
    # Igual que en el FSBL de 91 MHz: el BSP falla con compilacion paralela.
    bsp.write_text(text.replace('-j 6 --no-print-directory par_libs', '-j 1 --no-print-directory par_libs'))
    run('reset_patch', ['/usr/bin/python3', str(PATCH), '--psu-init', str(GENERATED / 'psu_init.c'),
                        '--hooks', str(GENERATED / 'xfsbl_hooks.c')])
    run('make', ['nice', '-n', '15', 'make', '-j1', '-C', str(GENERATED)], env)
    shutil.copy2(GENERATED / 'executable.elf', ELF)

    psu_before = GENERATED / 'psu_init.c.before_kr260'
    psu = GENERATED / 'psu_init.c'
    with zipfile.ZipFile(XSA) as archive:
        if psu_before.read_bytes() != archive.read('psu_init.c'):
            fail('El psu_init generado no coincide con el del XSA.')
    psu_text = psu.read_text()
    if re.search(PL0_WRITE, psu_text) is None or PL0_OTHER in psu_text:
        fail(f'El psu_init parcheado no configura PL0 solo con IOPLL/{DIVISOR}.')
    if 'KR260_RESET_HOLD_PATCH' not in psu_text or 'KR260_RESET_HOLD_PATCH' not in (GENERATED / 'xfsbl_hooks.c').read_text():
        fail('Falta el parche de reset.')

    # Fuentes frente al FSBL de 91 MHz: solo cambia PL0.
    source_diff = changed_lines(FSBL91 / 'generated/psu_init.c', psu)
    bad = [line for line in source_diff if not re.search(PL0_LINES, line)]
    if bad:
        fail(f'psu_init difiere del de 91 MHz en algo mas que PL0: {bad[:5]}')
    if changed_lines(FSBL91 / 'generated/xfsbl_hooks.c', GENERATED / 'xfsbl_hooks.c'):
        fail('Los hooks difieren de los del FSBL de 91 MHz.')

    # Binario frente al FSBL de 91 MHz.
    old = disassembly(FSBL91 / 'kr260_fsbl_91mhz_patched.elf')
    new = disassembly(ELF)
    if len(old) != len(new):
        fail(f'Distinta cantidad de instrucciones: {len(old)} contra {len(new)}.')
    machine_diff = [(a, b) for a, b in zip(old, new) if a != b]
    for a, b in machine_diff:
        print(f'  91 : {a.strip()}\n  100: {b.strip()}')
    # 0x01010A00 reemplaza a 0x01010B00. El compilador obtiene la constante siguiente
    # sumando a esa: 0x01010B00 + 0x902 = 0x01010A00 + 0xA02 = 0x01011402.
    if MHZ == 91:
        if machine_diff or source_diff:
            fail('El FSBL de 91 MHz difiere del de referencia.')
    elif (len(machine_diff) != 2 or '#0xa00' not in machine_diff[0][1] or '#0xa02' not in machine_diff[1][1]
            or 0x01010B00 + 0x902 != 0x01010A00 + 0xA02):
        fail(f'El binario difiere de forma inesperada: {len(machine_diff)} instrucciones.')
    build_date_bytes = check_sections_against_91(FSBL91 / 'kr260_fsbl_91mhz_patched.elf', ELF)

    header = ELF.read_bytes()[:64]
    if header[:5] != b'\x7fELF\x02' or int.from_bytes(header[18:20], 'little') != 183:
        fail('El ELF no es AArch64 de 64 bits.')
    entry = int.from_bytes(header[24:32], 'little')
    if entry != 0xfffc0000:
        fail(f'Punto de entrada inesperado: {entry:#x}')
    if sha(XSA) != xsa_before:
        fail('El XSA cambio durante la compilacion.')

    # El codigo de retencion del reset es identico al del FSBL de 91 MHz, ya verificado.
    manifest = dict(status='PASS', stage='fsbl_build', build_only=True, hardware_validated=False,
                    reset_hold_verified=True,
                    xsa_sha256=xsa_before, fsbl_elf_sha256=sha(ELF), elf_bytes=ELF.stat().st_size,
                    entry_hex=hex(entry), pl0=dict(source='IOPLL', divisor0=DIVISOR, divisor1=1, frequency_mhz=FREQUENCY),
                    reference_fsbl91=str(FSBL91 / 'kr260_fsbl_91mhz_patched.elf'),
                    source_lines_changed_from_91=len(source_diff),
                    instructions_changed_from_91=len(machine_diff),
                    build_date_bytes_changed_from_91=build_date_bytes)
    (BUILD / f'fsbl{MHZ}_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    files = sorted(p for p in PACKAGE.iterdir() if p.is_file() and p.name not in ('SHA256SUMS.txt', 'LEEME.md'))
    (PACKAGE / 'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in files))
    print(json.dumps(manifest, indent=2))
    print(f'FSBL{MHZ}_OK')


if __name__ == '__main__':
    main()
