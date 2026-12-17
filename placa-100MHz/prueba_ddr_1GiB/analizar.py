#!/usr/bin/env python3
"""Valida el buzón del barrido y las lecturas independientes del PS."""
import json
from pathlib import Path
import struct
import sys

START = 0x80001000
LIMIT = 0xBFFFE000
BLOCK_SIZE = 0x100000
MAGIC = 0x4444523147494231
PATTERN = 0x55AA55AA55AA55AA
MASK = (1 << 64) - 1


def extremos():
    addr = START
    while addr < LIMIT:
        end = min((addr & -BLOCK_SIZE) + BLOCK_SIZE, LIMIT)
        yield addr
        yield end - 8
        addr = end


def analizar(folder):
    session = json.loads((folder / "sesion.json").read_text())
    (magic, nonce, status, progress, errors, _, location, expected, actual, error_phase,
     csr_d, cycles, *blocks) = struct.unpack("<QQq13Q", (folder / "mailbox.bin").read_bytes())
    result = {
        "resultado": "INCOMPLETO",
        "fase": progress >> 16,
        "bloques_en_fase": progress & 0xFFFF,
        "bloques_por_pasada": blocks,
        "errores_cva6": errors,
        "csr_d": csr_d,
        "ciclos": cycles,
    }
    if status == -2:
        return dict(result, resultado="TRAP", mepc=hex(location), mcause=hex(expected), mtval=hex(actual))
    if (magic, nonce) != (MAGIC, session["nonce"]):
        return dict(result, detalle="El buzón no coincide con la sesión")
    if status == -3 or csr_d != 0:
        return dict(result, detalle="No se confirmó la D-cache apagada")
    positions = list(extremos())
    count = len(positions) // 2
    if (progress, blocks) == ((4 << 16) | count, [count] * 4) and status in (1, -1):
        result.update({
            "primera_direccion_cva6": hex(START),
            "ultima_direccion_cva6": hex(LIMIT - 1),
            "bytes_por_patron": LIMIT - START,
            "patrones_verificados": 2,
            "comparaciones_de_64_bits": 2 * (LIMIT - START) // 8,
        })
    else:
        return dict(result, detalle="Faltan pasadas completas")
    if status == -1 or errors:
        return dict(result, resultado="FALLO_DDR", primer_error_fase=error_phase,
                    direccion=hex(location), esperado=hex(expected), leido=hex(actual))

    samples = folder / "muestras_ps.txt"
    if not samples.is_file():
        return dict(result, detalle="Falta el muestreo independiente del PS")
    rows = samples.read_text().splitlines()
    if len(rows) != len(positions):
        return dict(result, detalle=f"Muestreo PS incompleto ({len(rows)}/{len(positions)})")
    ps_errors = 0
    first = None
    for address, line in zip(positions, rows):
        got_addr, low, high = (int(field, 16) for field in line.split())
        if got_addr != address:
            return dict(result, detalle=f"Dirección de muestra PS inesperada ({got_addr:#x})")
        got = (high << 32) | low
        want = MASK ^ address ^ PATTERN ^ nonce
        if got != want:
            ps_errors += 1
            if first is None:
                first = {"direccion_cva6": hex(address), "esperado": hex(want), "leido": hex(got)}
    result.update(muestras_ps_de_64_bits=len(rows), errores_ps=ps_errors)
    if ps_errors:
        return dict(result, resultado="FALLO_DDR", primer_error_ps=first)
    return dict(result, resultado="PASS_DDR_1GIB")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    try:
        result = analizar(folder)
    except (OSError, ValueError, KeyError, struct.error) as error:
        result = {"resultado": "INCOMPLETO", "detalle": str(error)}
    with (folder / "resultado.json").open("x") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(result["resultado"] != "PASS_DDR_1GIB")
